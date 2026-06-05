import docker
from datetime import datetime
from sqlalchemy.orm import Session
from models.database import VPC, Subnet, SecurityGroup, ActivityLog, gen_id


def create_vpc(db: Session, name: str, cidr_block: str = "10.0.0.0/16"):
    client = docker.from_env()
    vpc_id = gen_id("vpc")
    net_name = f"lc-{vpc_id}"

    try:
        net = client.networks.create(net_name, driver="bridge",
                                     labels={"localcloud.vpc_id": vpc_id, "localcloud.managed": "true"})
    except Exception as e:
        raise ValueError(f"Docker network error: {e}")

    vpc = VPC(id=vpc_id, name=name, cidr_block=cidr_block, network_name=net_name)
    db.add(vpc)

    db.add(Subnet(id=gen_id("sub"), vpc_id=vpc_id, name=f"{name}-subnet-1",
                  cidr_block=cidr_block.replace("/16", "/24"), availability_zone="local-1a"))

    db.add(SecurityGroup(
        id=gen_id("sg"), name="default", description=f"Default SG for {name}",
        vpc_id=vpc_id,
        inbound_rules=[
            {"protocol": "tcp", "port": "22",  "cidr": "0.0.0.0/0", "desc": "SSH"},
            {"protocol": "tcp", "port": "80",  "cidr": "0.0.0.0/0", "desc": "HTTP"},
            {"protocol": "tcp", "port": "443", "cidr": "0.0.0.0/0", "desc": "HTTPS"},
            {"protocol": "icmp","port": "-1",  "cidr": "0.0.0.0/0", "desc": "ICMP"},
        ],
        outbound_rules=[{"protocol": "all", "port": "all", "cidr": "0.0.0.0/0", "desc": "All outbound"}],
    ))

    db.add(ActivityLog(service="VPC", action="CreateVpc", resource_id=vpc_id, resource_name=name))
    db.commit()
    return vpc


def delete_vpc(db: Session, vpc_id: str):
    vpc = db.query(VPC).filter(VPC.id == vpc_id).first()
    if not vpc:
        raise ValueError("VPC not found")
    if vpc.is_default:
        raise ValueError("Cannot delete the default VPC")

    if vpc.network_name:
        try:
            docker.from_env().networks.get(vpc.network_name).remove()
        except Exception:
            pass

    db.query(Subnet).filter(Subnet.vpc_id == vpc_id).delete()
    db.query(SecurityGroup).filter(SecurityGroup.vpc_id == vpc_id).delete()
    db.delete(vpc)
    db.add(ActivityLog(service="VPC", action="DeleteVpc", resource_id=vpc_id, resource_name=vpc.name))
    db.commit()
    return True


def create_security_group(db: Session, name: str, desc: str, vpc_id: str,
                           inbound: list, outbound: list):
    sg = SecurityGroup(id=gen_id("sg"), name=name, description=desc,
                       vpc_id=vpc_id, inbound_rules=inbound, outbound_rules=outbound)
    db.add(sg)
    db.add(ActivityLog(service="EC2", action="CreateSecurityGroup", resource_id=sg.id, resource_name=name))
    db.commit()
    return sg


def list_vpcs(db: Session):
    return db.query(VPC).filter(VPC.status != "deleted").order_by(VPC.created_at).all()


def get_vpc_resources(db: Session, vpc_id: str):
    from models.database import Instance
    vpc = db.query(VPC).filter(VPC.id == vpc_id).first()
    if not vpc:
        raise ValueError("VPC not found")
    return {
        "vpc": vpc,
        "subnets": db.query(Subnet).filter(Subnet.vpc_id == vpc_id).all(),
        "security_groups": db.query(SecurityGroup).filter(SecurityGroup.vpc_id == vpc_id).all(),
        "instances": db.query(Instance).filter(Instance.vpc_id == vpc_id,
                                                Instance.status != "terminated").all(),
    }
