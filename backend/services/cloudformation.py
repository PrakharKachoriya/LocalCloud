import json
import re
from datetime import datetime

try:
    import yaml
except ImportError:
    yaml = None

from models.database import CFStack, CFStackResource, ActivityLog, gen_id, SessionLocal


def _parse_template(body):
    try:
        if yaml:
            return yaml.safe_load(body)
    except Exception:
        pass
    return json.loads(body)


def _resolve_ref(logical_id, params, resources_map):
    if logical_id in params:
        return params[logical_id]
    if logical_id in resources_map:
        return resources_map[logical_id]
    return logical_id


def _resolve_value(value, params, resources_map):
    if isinstance(value, dict):
        if "Ref" in value:
            return _resolve_ref(value["Ref"], params, resources_map)
        if "Fn::Sub" in value:
            s = value["Fn::Sub"]
            for k, v in {**params, **resources_map}.items():
                s = s.replace(f"${{{k}}}", str(v))
            return s
        return {k: _resolve_value(v, params, resources_map) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_value(i, params, resources_map) for i in value]
    return value


def _provision_resource(db, resource_type, props, params, resources_map):
    rt = resource_type.replace("LocalCloud::", "").replace("AWS::", "").lower()

    if "s3::bucket" in rt:
        from services.storage import create_bucket
        name = props.get("BucketName", gen_id("bucket"))
        name = _resolve_value(name, params, resources_map)
        b = create_bucket(db, name)
        return b.id

    elif "sqs::queue" in rt:
        from services.sqs import create_queue
        name = props.get("QueueName", gen_id("queue"))
        name = _resolve_value(name, params, resources_map)
        vt = int(props.get("VisibilityTimeout", 30))
        q = create_queue(db, name, vt)
        return q.id

    elif "sns::topic" in rt:
        from services.sns import create_topic
        name = props.get("TopicName", gen_id("topic"))
        name = _resolve_value(name, params, resources_map)
        t = create_topic(db, name, props.get("DisplayName", ""))
        return t.id

    elif "lambda::function" in rt:
        from services.lambda_svc import create_function
        name = props.get("FunctionName", gen_id("fn"))
        name = _resolve_value(name, params, resources_map)
        runtime = props.get("Runtime", "python3.11")
        code = props.get("Code", {}).get("ZipFile", 'print("Hello from CloudFormation!")')
        fn = create_function(db, name, runtime, code,
                             props.get("Description", ""),
                             int(props.get("Timeout", 30)),
                             int(props.get("MemorySize", 128)))
        return fn.id

    elif "rds::dbinstance" in rt:
        from services.rds import create_instance
        name = props.get("DBInstanceIdentifier", gen_id("rds"))
        name = _resolve_value(name, params, resources_map)
        engine = props.get("Engine", "postgres")
        inst = create_instance(db, name, engine, props.get("DBInstanceClass", "db.t1.micro"),
                               props.get("MasterUsername", "admin"),
                               props.get("MasterUserPassword", "password123"))
        return inst.id

    raise ValueError(f"Unsupported resource type: {resource_type}")


def create_stack(db, name, template_body, parameters=None):
    if db.query(CFStack).filter(CFStack.name == name).first():
        raise ValueError(f"Stack '{name}' already exists")

    stack = CFStack(id=gen_id("stack"), name=name, status="CREATE_IN_PROGRESS",
                    template_body=template_body, parameters=parameters or {})
    db.add(stack)
    db.commit()
    db.refresh(stack)

    try:
        tmpl = _parse_template(template_body)
        # Merge default parameter values with provided ones
        param_defs = tmpl.get("Parameters", {})
        resolved_params = {}
        for k, v in param_defs.items():
            resolved_params[k] = (parameters or {}).get(k, v.get("Default", ""))
        for k, v in (parameters or {}).items():
            resolved_params[k] = v

        resources = tmpl.get("Resources", {})
        resources_map = {}  # logical_id → physical_id
        failed = False

        for logical_id, res_def in resources.items():
            sr = CFStackResource(stack_id=stack.id, logical_id=logical_id,
                                 resource_type=res_def["Type"],
                                 status="CREATE_IN_PROGRESS")
            db.add(sr)
            db.commit()
            try:
                props = {k: _resolve_value(v, resolved_params, resources_map)
                         for k, v in res_def.get("Properties", {}).items()}
                physical_id = _provision_resource(db, res_def["Type"], props,
                                                   resolved_params, resources_map)
                resources_map[logical_id] = physical_id
                sr.physical_id = physical_id
                sr.status = "CREATE_COMPLETE"
                db.commit()
            except Exception as e:
                sr.status = "CREATE_FAILED"
                db.commit()
                failed = True

        # Resolve outputs
        outputs = {}
        for k, v in tmpl.get("Outputs", {}).items():
            try:
                outputs[k] = _resolve_value(v.get("Value", ""), resolved_params, resources_map)
            except Exception:
                outputs[k] = ""

        stack.outputs = outputs
        stack.status = "CREATE_FAILED" if failed else "CREATE_COMPLETE"
        stack.updated_at = datetime.utcnow()
        db.commit()

    except Exception as e:
        stack.status = "CREATE_FAILED"
        db.commit()

    db.add(ActivityLog(service="CloudFormation", action="CreateStack", resource_id=stack.id,
                       resource_name=name, status=stack.status, message=""))
    db.commit()
    db.refresh(stack)
    return stack


def delete_stack(db, stack_id):
    stack = db.query(CFStack).filter(CFStack.id == stack_id).first()
    if not stack:
        return False
    stack.status = "DELETE_IN_PROGRESS"
    db.commit()

    resources = db.query(CFStackResource).filter(
        CFStackResource.stack_id == stack_id
    ).order_by(CFStackResource.id.desc()).all()

    for res in resources:
        try:
            if res.physical_id:
                _delete_resource(db, res.resource_type, res.physical_id)
            res.status = "DELETE_COMPLETE"
            db.commit()
        except Exception:
            res.status = "DELETE_FAILED"
            db.commit()

    db.add(ActivityLog(service="CloudFormation", action="DeleteStack", resource_id=stack_id,
                       resource_name=stack.name, status="success", message=""))
    db.query(CFStackResource).filter(CFStackResource.stack_id == stack_id).delete()
    db.delete(stack)
    db.commit()
    return True


def _delete_resource(db, resource_type, physical_id):
    rt = resource_type.replace("LocalCloud::", "").replace("AWS::", "").lower()
    if "s3::bucket" in rt:
        from services.storage import delete_bucket
        delete_bucket(db, physical_id)
    elif "sqs::queue" in rt:
        from services.sqs import delete_queue
        delete_queue(db, physical_id)
    elif "sns::topic" in rt:
        from services.sns import delete_topic
        delete_topic(db, physical_id)
    elif "lambda::function" in rt:
        from services.lambda_svc import delete_function
        delete_function(db, physical_id)


def list_stacks(db):
    return db.query(CFStack).order_by(CFStack.created_at.desc()).all()


def describe_stack(db, stack_id):
    stack = db.query(CFStack).filter(CFStack.id == stack_id).first()
    if not stack:
        return None
    resources = db.query(CFStackResource).filter(CFStackResource.stack_id == stack_id).all()
    return {"stack": stack, "resources": resources}
