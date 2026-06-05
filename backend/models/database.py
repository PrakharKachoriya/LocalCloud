from sqlalchemy import create_engine, Column, String, Integer, DateTime, Boolean, Text, ForeignKey, Float
from sqlalchemy.orm import DeclarativeBase, sessionmaker, relationship
from sqlalchemy.types import JSON
import uuid
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent.parent
DB_PATH = BASE_DIR / "data" / "localcloud.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def gen_id(prefix="r"):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class Instance(Base):
    __tablename__ = "instances"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    instance_type = Column(String, nullable=False)
    image = Column(String, nullable=False)
    image_name = Column(String)
    status = Column(String, default="pending")
    container_id = Column(String)
    vpc_id = Column(String, ForeignKey("vpcs.id"), nullable=True)
    public_ip = Column(String)
    private_ip = Column(String)
    key_pair = Column(String)
    security_groups = Column(JSON, default=list)
    tags = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    launched_at = Column(DateTime)
    stopped_at = Column(DateTime)


class VPC(Base):
    __tablename__ = "vpcs"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    cidr_block = Column(String, default="10.0.0.0/16")
    status = Column(String, default="available")
    is_default = Column(Boolean, default=False)
    network_name = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class Subnet(Base):
    __tablename__ = "subnets"
    id = Column(String, primary_key=True)
    vpc_id = Column(String, ForeignKey("vpcs.id"))
    name = Column(String)
    cidr_block = Column(String)
    availability_zone = Column(String, default="local-1a")
    is_public = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class SecurityGroup(Base):
    __tablename__ = "security_groups"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(String)
    vpc_id = Column(String, ForeignKey("vpcs.id"), nullable=True)
    inbound_rules = Column(JSON, default=list)
    outbound_rules = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)


class Bucket(Base):
    __tablename__ = "buckets"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    region = Column(String, default="local-1")
    is_public = Column(Boolean, default=False)
    versioning = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class BucketObject(Base):
    __tablename__ = "bucket_objects"
    id = Column(String, primary_key=True)
    bucket_id = Column(String, ForeignKey("buckets.id"), nullable=False)
    key = Column(String, nullable=False)
    size = Column(Integer, default=0)
    content_type = Column(String, default="application/octet-stream")
    etag = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    service = Column(String)
    action = Column(String)
    resource_id = Column(String)
    resource_name = Column(String)
    status = Column(String, default="success")
    message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class KeyPair(Base):
    __tablename__ = "key_pairs"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    fingerprint = Column(String)
    public_key = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class LoadBalancer(Base):
    __tablename__ = "load_balancers"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    algorithm = Column(String, default="round_robin")   # round_robin | least_conn | ip_hash
    scheme = Column(String, default="internet-facing")  # internet-facing | internal
    status = Column(String, default="provisioning")     # provisioning | active | inactive | error
    vpc_id = Column(String, ForeignKey("vpcs.id"), nullable=True)
    target_instance_ids = Column(JSON, default=list)    # list of instance IDs
    listeners = Column(JSON, default=list)              # [{port, protocol}]
    container_id = Column(String)
    host_port = Column(Integer)                         # exposed host port
    dns_name = Column(String)                           # e.g. my-lb.localcloud.internal
    created_at = Column(DateTime, default=datetime.utcnow)


class DNSZone(Base):
    __tablename__ = "dns_zones"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)   # e.g. localcloud.internal
    description = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class DNSRecord(Base):
    __tablename__ = "dns_records"
    id = Column(String, primary_key=True)
    zone_id = Column(String, ForeignKey("dns_zones.id"), nullable=False)
    name = Column(String, nullable=False)               # e.g. web or web.localcloud.internal
    record_type = Column(String, nullable=False)        # A, CNAME, TXT, MX
    value = Column(String, nullable=False)
    ttl = Column(Integer, default=300)
    created_at = Column(DateTime, default=datetime.utcnow)


class Secret(Base):
    __tablename__ = "secrets"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)  # e.g. /prod/db/password
    description = Column(String)
    value_encrypted = Column(Text, nullable=False)
    version = Column(Integer, default=1)
    tags = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class RDSInstance(Base):
    __tablename__ = "rds_instances"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    engine = Column(String, nullable=False)
    engine_version = Column(String)
    instance_class = Column(String, default="db.t1.micro")
    status = Column(String, default="creating")       # creating|available|stopped|deleting|error
    container_id = Column(String)
    host_port = Column(Integer)
    db_name = Column(String, default="localcloud")
    master_username = Column(String)
    master_password_enc = Column(String)
    vpc_id = Column(String, ForeignKey("vpcs.id"), nullable=True)
    storage_gb = Column(Integer, default=20)
    endpoint = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


class AutoScalingGroup(Base):
    __tablename__ = "auto_scaling_groups"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    min_size = Column(Integer, default=1)
    max_size = Column(Integer, default=3)
    desired_capacity = Column(Integer, default=1)
    instance_type = Column(String, default="t1.micro")
    image = Column(String, default="ubuntu:22.04")
    vpc_id = Column(String, ForeignKey("vpcs.id"), nullable=True)
    security_group_ids = Column(JSON, default=list)
    scale_out_cpu = Column(Integer, default=70)
    scale_in_cpu = Column(Integer, default=30)
    cooldown_seconds = Column(Integer, default=120)
    status = Column(String, default="active")
    instance_ids = Column(JSON, default=list)
    last_scaling_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ScalingActivity(Base):
    __tablename__ = "scaling_activities"
    id = Column(Integer, primary_key=True, autoincrement=True)
    asg_id = Column(String, ForeignKey("auto_scaling_groups.id"))
    activity_type = Column(String)
    description = Column(Text)
    instance_id = Column(String, nullable=True)
    status = Column(String, default="success")
    created_at = Column(DateTime, default=datetime.utcnow)


class MetricPoint(Base):
    __tablename__ = "metric_points"
    id = Column(Integer, primary_key=True, autoincrement=True)
    resource_id = Column(String, index=True)
    resource_type = Column(String)
    metric_name = Column(String)
    value = Column(Float)
    collected_at = Column(DateTime, default=datetime.utcnow, index=True)


class LambdaFunction(Base):
    __tablename__ = "lambda_functions"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    runtime = Column(String, nullable=False)       # python3.11 | python3.9 | nodejs18 | bash
    description = Column(String, default="")
    code = Column(Text, nullable=False)            # source code stored directly
    timeout = Column(Integer, default=30)          # seconds
    memory_mb = Column(Integer, default=128)
    env_vars = Column(JSON, default=dict)          # {KEY: VALUE}
    status = Column(String, default="active")
    invocation_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class LambdaInvocation(Base):
    __tablename__ = "lambda_invocations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    function_id = Column(String, ForeignKey("lambda_functions.id"))
    status = Column(String, default="running")     # running | success | error | timeout
    logs = Column(Text, default="")
    duration_ms = Column(Integer, default=0)
    exit_code = Column(Integer, nullable=True)
    invoked_at = Column(DateTime, default=datetime.utcnow)


class SQSQueue(Base):
    __tablename__ = "sqs_queues"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    visibility_timeout = Column(Integer, default=30)   # seconds message is hidden after receive
    message_retention = Column(Integer, default=86400) # seconds to keep messages (1 day default)
    max_message_size = Column(Integer, default=262144)  # 256KB
    created_at = Column(DateTime, default=datetime.utcnow)


class SQSMessage(Base):
    __tablename__ = "sqs_messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    queue_id = Column(String, ForeignKey("sqs_queues.id"), nullable=False)
    message_id = Column(String, unique=True, nullable=False)  # gen_id("msg")
    body = Column(Text, nullable=False)
    receipt_handle = Column(String, nullable=True)    # set when received
    visible_after = Column(DateTime, nullable=True)   # None = visible now
    receive_count = Column(Integer, default=0)
    sent_at = Column(DateTime, default=datetime.utcnow)
    is_deleted = Column(Boolean, default=False)


# ── SNS ─────────────────────────────────────────────────────────────────────

class SNSTopic(Base):
    __tablename__ = "sns_topics"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    display_name = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class SNSSubscription(Base):
    __tablename__ = "sns_subscriptions"
    id = Column(String, primary_key=True)
    topic_id = Column(String, ForeignKey("sns_topics.id"), nullable=False)
    protocol = Column(String, nullable=False)   # sqs | http | https | email
    endpoint = Column(String, nullable=False)   # queue_id, URL, or email
    status = Column(String, default="confirmed")
    created_at = Column(DateTime, default=datetime.utcnow)


# ── API Gateway ──────────────────────────────────────────────────────────────

class APIGateway(Base):
    __tablename__ = "api_gateways"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, default="")
    stage = Column(String, default="prod")
    created_at = Column(DateTime, default=datetime.utcnow)


class APIRoute(Base):
    __tablename__ = "api_routes"
    id = Column(String, primary_key=True)
    api_id = Column(String, ForeignKey("api_gateways.id"), nullable=False)
    method = Column(String, nullable=False)         # GET POST PUT DELETE ANY
    path = Column(String, nullable=False)           # /users  /users/{id}
    integration_type = Column(String, nullable=False)  # lambda | http
    integration_target = Column(String, nullable=False) # fn_id or URL
    created_at = Column(DateTime, default=datetime.utcnow)


# ── ElastiCache ──────────────────────────────────────────────────────────────

class CacheCluster(Base):
    __tablename__ = "cache_clusters"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    engine = Column(String, nullable=False)         # redis | memcached
    node_type = Column(String, default="cache.t1.micro")
    num_nodes = Column(Integer, default=1)
    status = Column(String, default="creating")     # creating|available|stopped|deleting|error
    container_id = Column(String)
    host_port = Column(Integer)
    endpoint = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)


# ── Parameter Store (SSM) ────────────────────────────────────────────────────

class SSMParameter(Base):
    __tablename__ = "ssm_parameters"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)   # e.g. /app/prod/db_url
    param_type = Column(String, default="String")        # String | SecureString | StringList
    value = Column(Text, nullable=False)
    description = Column(String, default="")
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


# ── ECS ──────────────────────────────────────────────────────────────────────

class ECSCluster(Base):
    __tablename__ = "ecs_clusters"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    status = Column(String, default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)


class ECSTaskDefinition(Base):
    __tablename__ = "ecs_task_definitions"
    id = Column(String, primary_key=True)
    family = Column(String, nullable=False)
    revision = Column(Integer, default=1)
    cpu = Column(String, default="256")      # "256" = 0.25 vCPU
    memory = Column(String, default="512")   # MB
    image = Column(String, nullable=False)
    command = Column(JSON, default=list)     # ["python", "app.py"]
    env_vars = Column(JSON, default=dict)
    status = Column(String, default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)


class ECSTask(Base):
    __tablename__ = "ecs_tasks"
    id = Column(String, primary_key=True)
    cluster_id = Column(String, ForeignKey("ecs_clusters.id"), nullable=False)
    task_def_id = Column(String, ForeignKey("ecs_task_definitions.id"), nullable=False)
    status = Column(String, default="PENDING")  # PENDING|RUNNING|STOPPED
    container_id = Column(String)
    last_status = Column(String, default="PENDING")
    started_at = Column(DateTime, nullable=True)
    stopped_at = Column(DateTime, nullable=True)
    stop_code = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# ── EventBridge ──────────────────────────────────────────────────────────────

class EventBus(Base):
    __tablename__ = "event_buses"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class EventRule(Base):
    __tablename__ = "event_rules"
    id = Column(String, primary_key=True)
    bus_id = Column(String, ForeignKey("event_buses.id"), nullable=False)
    name = Column(String, nullable=False)
    state = Column(String, default="ENABLED")          # ENABLED | DISABLED
    rule_type = Column(String, default="schedule")     # schedule | pattern
    schedule_expression = Column(String, nullable=True) # rate(5 minutes) | cron(0 12 * * ? *)
    event_pattern = Column(Text, nullable=True)        # JSON pattern
    description = Column(String, default="")
    last_fired_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class EventTarget(Base):
    __tablename__ = "event_targets"
    id = Column(String, primary_key=True)
    rule_id = Column(String, ForeignKey("event_rules.id"), nullable=False)
    target_type = Column(String, nullable=False)   # lambda | sqs | sns
    target_id = Column(String, nullable=False)     # fn_id / queue_id / topic_id
    input_json = Column(Text, nullable=True)       # static JSON override
    created_at = Column(DateTime, default=datetime.utcnow)


# ── CloudFormation ───────────────────────────────────────────────────────────

class CFStack(Base):
    __tablename__ = "cf_stacks"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    status = Column(String, default="CREATE_IN_PROGRESS")
    template_body = Column(Text, nullable=False)
    parameters = Column(JSON, default=dict)
    outputs = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class CFStackResource(Base):
    __tablename__ = "cf_stack_resources"
    id = Column(Integer, primary_key=True, autoincrement=True)
    stack_id = Column(String, ForeignKey("cf_stacks.id"), nullable=False)
    logical_id = Column(String, nullable=False)
    resource_type = Column(String, nullable=False)
    physical_id = Column(String, nullable=True)
    status = Column(String, default="CREATE_IN_PROGRESS")
    created_at = Column(DateTime, default=datetime.utcnow)


# ── IAM ──────────────────────────────────────────────────────────────────────

class IAMUser(Base):
    __tablename__ = "iam_users"
    id = Column(String, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    email = Column(String, default="")
    access_key_id = Column(String, unique=True)
    secret_access_key_enc = Column(String)
    status = Column(String, default="Active")   # Active | Inactive
    created_at = Column(DateTime, default=datetime.utcnow)


class IAMGroup(Base):
    __tablename__ = "iam_groups"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class IAMRole(Base):
    __tablename__ = "iam_roles"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, default="")
    trust_policy = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class IAMPolicy(Base):
    __tablename__ = "iam_policies"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, default="")
    policy_document = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class IAMAttachment(Base):
    """Polymorphic policy attachment: user|role|group → policy"""
    __tablename__ = "iam_attachments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String, nullable=False)   # user | role | group
    entity_id = Column(String, nullable=False)
    policy_id = Column(String, ForeignKey("iam_policies.id"), nullable=False)


class IAMGroupMembership(Base):
    __tablename__ = "iam_group_memberships"
    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(String, ForeignKey("iam_groups.id"), nullable=False)
    user_id = Column(String, ForeignKey("iam_users.id"), nullable=False)


# ── DynamoDB ─────────────────────────────────────────────────────────────────

class DynamoTable(Base):
    __tablename__ = "dynamo_tables"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    partition_key = Column(String, nullable=False)        # attribute name
    partition_key_type = Column(String, default="S")      # S | N
    sort_key = Column(String, nullable=True)
    sort_key_type = Column(String, nullable=True)
    billing_mode = Column(String, default="PAY_PER_REQUEST")
    read_capacity = Column(Integer, default=5)
    write_capacity = Column(Integer, default=5)
    status = Column(String, default="ACTIVE")
    item_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class DynamoItem(Base):
    __tablename__ = "dynamo_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    table_id = Column(String, ForeignKey("dynamo_tables.id"), nullable=False)
    pk_value = Column(String, nullable=False)
    sk_value = Column(String, nullable=True)
    attributes = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


# ── Step Functions ───────────────────────────────────────────────────────────

class SFStateMachine(Base):
    __tablename__ = "sf_state_machines"
    id = Column(String, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    definition = Column(Text, nullable=False)   # ASL JSON
    status = Column(String, default="ACTIVE")
    created_at = Column(DateTime, default=datetime.utcnow)


class SFExecution(Base):
    __tablename__ = "sf_executions"
    id = Column(String, primary_key=True)
    state_machine_id = Column(String, ForeignKey("sf_state_machines.id"), nullable=False)
    status = Column(String, default="RUNNING")  # RUNNING|SUCCEEDED|FAILED|ABORTED
    input_json = Column(Text, default="{}")
    output_json = Column(Text, nullable=True)
    current_state = Column(String, nullable=True)
    execution_log = Column(Text, default="")
    started_at = Column(DateTime, default=datetime.utcnow)
    stopped_at = Column(DateTime, nullable=True)
