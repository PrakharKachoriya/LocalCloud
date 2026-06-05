package db

import (
	"encoding/json"
	"time"

	"gorm.io/driver/sqlite"
	"gorm.io/gorm"
	"gorm.io/gorm/logger"
)

var DB *gorm.DB

func Init(path string) error {
	var err error
	DB, err = gorm.Open(sqlite.Open(path), &gorm.Config{
		Logger: logger.Default.LogMode(logger.Silent),
	})
	if err != nil {
		return err
	}
	db, _ := DB.DB()
	db.SetMaxOpenConns(1) // SQLite is single-writer
	return DB.AutoMigrate(
		&Instance{}, &VPC{}, &Subnet{}, &SecurityGroup{},
		&Bucket{}, &BucketObject{}, &ActivityLog{}, &KeyPair{},
		&LoadBalancer{}, &DNSZone{}, &DNSRecord{}, &Secret{},
		&RDSInstance{}, &AutoScalingGroup{}, &ScalingActivity{},
		&MetricPoint{}, &LambdaFunction{}, &LambdaInvocation{},
		&SQSQueue{}, &SQSMessage{},
		&SNSTopic{}, &SNSSubscription{},
		&APIGateway{}, &APIRoute{},
		&CacheCluster{}, &SSMParameter{},
		&ECSCluster{}, &ECSTaskDefinition{}, &ECSTask{},
		&EventBus{}, &EventRule{}, &EventTarget{},
		&CFStack{}, &CFStackResource{},
		&IAMUser{}, &IAMGroup{}, &IAMRole{}, &IAMPolicy{},
		&IAMAttachment{}, &IAMGroupMembership{},
		&DynamoTable{}, &DynamoItem{},
		&SFStateMachine{}, &SFExecution{},
	)
}

// ── Helpers ──────────────────────────────────────────────────────────────────

type JSON map[string]interface{}

func (j JSON) Value() (string, error) {
	b, err := json.Marshal(j)
	return string(b), err
}

// ── Core ─────────────────────────────────────────────────────────────────────

type Instance struct {
	ID             string    `gorm:"primaryKey" json:"id"`
	Name           string    `json:"name"`
	InstanceType   string    `json:"instance_type"`
	Image          string    `json:"image"`
	ImageName      string    `json:"image_name"`
	Status         string    `gorm:"default:pending" json:"status"`
	ContainerID    string    `json:"container_id"`
	VPCID          string    `json:"vpc_id"`
	PublicIP       string    `json:"public_ip"`
	PrivateIP      string    `json:"private_ip"`
	KeyPair        string    `json:"key_pair"`
	SecurityGroups string    `json:"security_groups"` // JSON array
	Tags           string    `json:"tags"`            // JSON object
	CreatedAt      time.Time `json:"created_at"`
	LaunchedAt     *time.Time `json:"launched_at"`
	StoppedAt      *time.Time `json:"stopped_at"`
}

type VPC struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `json:"name"`
	CIDRBlock   string    `gorm:"default:10.0.0.0/16" json:"cidr_block"`
	Status      string    `gorm:"default:available" json:"status"`
	IsDefault   bool      `json:"is_default"`
	NetworkName string    `json:"network_name"`
	CreatedAt   time.Time `json:"created_at"`
}

type Subnet struct {
	ID               string    `gorm:"primaryKey" json:"id"`
	VPCID            string    `json:"vpc_id"`
	Name             string    `json:"name"`
	CIDRBlock        string    `json:"cidr_block"`
	AvailabilityZone string    `gorm:"default:local-1a" json:"availability_zone"`
	IsPublic         bool      `gorm:"default:true" json:"is_public"`
	CreatedAt        time.Time `json:"created_at"`
}

type SecurityGroup struct {
	ID            string    `gorm:"primaryKey" json:"id"`
	Name          string    `json:"name"`
	Description   string    `json:"description"`
	VPCID         string    `json:"vpc_id"`
	InboundRules  string    `json:"inbound_rules"`
	OutboundRules string    `json:"outbound_rules"`
	CreatedAt     time.Time `json:"created_at"`
}

type Bucket struct {
	ID         string    `gorm:"primaryKey" json:"id"`
	Name       string    `gorm:"unique" json:"name"`
	Region     string    `gorm:"default:local-1" json:"region"`
	IsPublic   bool      `json:"is_public"`
	Versioning bool      `json:"versioning"`
	CreatedAt  time.Time `json:"created_at"`
}

type BucketObject struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	BucketID    string    `json:"bucket_id"`
	Key         string    `json:"key"`
	Size        int64     `json:"size"`
	ContentType string    `gorm:"default:application/octet-stream" json:"content_type"`
	ETag        string    `json:"etag"`
	CreatedAt   time.Time `json:"created_at"`
}

type ActivityLog struct {
	ID           uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	Service      string    `json:"service"`
	Action       string    `json:"action"`
	ResourceID   string    `json:"resource_id"`
	ResourceName string    `json:"resource_name"`
	Status       string    `gorm:"default:success" json:"status"`
	Message      string    `json:"message"`
	CreatedAt    time.Time `json:"created_at"`
}

type KeyPair struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Fingerprint string    `json:"fingerprint"`
	PublicKey   string    `json:"public_key"`
	CreatedAt   time.Time `json:"created_at"`
}

type LoadBalancer struct {
	ID                string    `gorm:"primaryKey" json:"id"`
	Name              string    `gorm:"unique" json:"name"`
	Algorithm         string    `gorm:"default:round_robin" json:"algorithm"`
	Scheme            string    `gorm:"default:internet-facing" json:"scheme"`
	Status            string    `gorm:"default:provisioning" json:"status"`
	VPCID             string    `json:"vpc_id"`
	TargetInstanceIDs string    `json:"target_instance_ids"`
	Listeners         string    `json:"listeners"`
	ContainerID       string    `json:"container_id"`
	HostPort          int       `json:"host_port"`
	DNSName           string    `json:"dns_name"`
	CreatedAt         time.Time `json:"created_at"`
}

type DNSZone struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Description string    `json:"description"`
	CreatedAt   time.Time `json:"created_at"`
}

type DNSRecord struct {
	ID         string    `gorm:"primaryKey" json:"id"`
	ZoneID     string    `json:"zone_id"`
	Name       string    `json:"name"`
	RecordType string    `json:"record_type"`
	Value      string    `json:"value"`
	TTL        int       `gorm:"default:300" json:"ttl"`
	CreatedAt  time.Time `json:"created_at"`
}

type Secret struct {
	ID             string    `gorm:"primaryKey" json:"id"`
	Name           string    `gorm:"unique" json:"name"`
	Description    string    `json:"description"`
	ValueEncrypted string    `json:"value_encrypted"`
	Version        int       `gorm:"default:1" json:"version"`
	Tags           string    `json:"tags"`
	CreatedAt      time.Time `json:"created_at"`
	UpdatedAt      time.Time `json:"updated_at"`
}

type RDSInstance struct {
	ID                string    `gorm:"primaryKey" json:"id"`
	Name              string    `gorm:"unique" json:"name"`
	Engine            string    `json:"engine"`
	EngineVersion     string    `json:"engine_version"`
	InstanceClass     string    `gorm:"default:db.t1.micro" json:"instance_class"`
	Status            string    `gorm:"default:creating" json:"status"`
	ContainerID       string    `json:"container_id"`
	HostPort          int       `json:"host_port"`
	DBName            string    `gorm:"default:localcloud" json:"db_name"`
	MasterUsername    string    `json:"master_username"`
	MasterPasswordEnc string    `json:"master_password_enc"`
	VPCID             string    `json:"vpc_id"`
	StorageGB         int       `gorm:"default:20" json:"storage_gb"`
	Endpoint          string    `json:"endpoint"`
	CreatedAt         time.Time `json:"created_at"`
}

type AutoScalingGroup struct {
	ID              string     `gorm:"primaryKey" json:"id"`
	Name            string     `gorm:"unique" json:"name"`
	MinSize         int        `gorm:"default:1" json:"min_size"`
	MaxSize         int        `gorm:"default:3" json:"max_size"`
	DesiredCapacity int        `gorm:"default:1" json:"desired_capacity"`
	InstanceType    string     `gorm:"default:t1.micro" json:"instance_type"`
	Image           string     `gorm:"default:ubuntu:22.04" json:"image"`
	VPCID           string     `json:"vpc_id"`
	ScaleOutCPU     int        `gorm:"default:70" json:"scale_out_cpu"`
	ScaleInCPU      int        `gorm:"default:30" json:"scale_in_cpu"`
	CooldownSeconds int        `gorm:"default:120" json:"cooldown_seconds"`
	Status          string     `gorm:"default:active" json:"status"`
	InstanceIDs     string     `json:"instance_ids"`
	LastScalingAt   *time.Time `json:"last_scaling_at"`
	CreatedAt       time.Time  `json:"created_at"`
}

type ScalingActivity struct {
	ID          uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	ASGID       string    `json:"asg_id"`
	ActivityType string   `json:"activity_type"`
	Description string    `json:"description"`
	InstanceID  string    `json:"instance_id"`
	Status      string    `gorm:"default:success" json:"status"`
	CreatedAt   time.Time `json:"created_at"`
}

type MetricPoint struct {
	ID           uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	ResourceID   string    `gorm:"index" json:"resource_id"`
	ResourceType string    `json:"resource_type"`
	MetricName   string    `json:"metric_name"`
	Value        float64   `json:"value"`
	CollectedAt  time.Time `gorm:"index" json:"collected_at"`
}

// ── Lambda ────────────────────────────────────────────────────────────────────

type LambdaFunction struct {
	ID              string    `gorm:"primaryKey" json:"id"`
	Name            string    `gorm:"unique" json:"name"`
	Runtime         string    `json:"runtime"`
	Description     string    `json:"description"`
	Code            string    `json:"code"`
	Timeout         int       `gorm:"default:30" json:"timeout"`
	MemoryMB        int       `gorm:"default:128" json:"memory_mb"`
	EnvVars         string    `json:"env_vars"`
	Status          string    `gorm:"default:active" json:"status"`
	InvocationCount int       `json:"invocation_count"`
	CreatedAt       time.Time `json:"created_at"`
	UpdatedAt       time.Time `json:"updated_at"`
}

type LambdaInvocation struct {
	ID         uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	FunctionID string    `json:"function_id"`
	Status     string    `gorm:"default:running" json:"status"`
	Logs       string    `json:"logs"`
	DurationMS int       `json:"duration_ms"`
	ExitCode   *int      `json:"exit_code"`
	InvokedAt  time.Time `json:"invoked_at"`
}

// ── SQS ───────────────────────────────────────────────────────────────────────

type SQSQueue struct {
	ID               string    `gorm:"primaryKey" json:"id"`
	Name             string    `gorm:"unique" json:"name"`
	VisibilityTimeout int      `gorm:"default:30" json:"visibility_timeout"`
	MessageRetention int       `gorm:"default:86400" json:"message_retention"`
	MaxMessageSize   int       `gorm:"default:262144" json:"max_message_size"`
	CreatedAt        time.Time `json:"created_at"`
}

type SQSMessage struct {
	ID            uint       `gorm:"primaryKey;autoIncrement" json:"id"`
	QueueID       string     `json:"queue_id"`
	MessageID     string     `gorm:"unique" json:"message_id"`
	Body          string     `json:"body"`
	ReceiptHandle string     `json:"receipt_handle"`
	VisibleAfter  *time.Time `json:"visible_after"`
	ReceiveCount  int        `json:"receive_count"`
	SentAt        time.Time  `json:"sent_at"`
	IsDeleted     bool       `json:"is_deleted"`
}

// ── SNS ───────────────────────────────────────────────────────────────────────

type SNSTopic struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	DisplayName string    `json:"display_name"`
	CreatedAt   time.Time `json:"created_at"`
}

type SNSSubscription struct {
	ID        string    `gorm:"primaryKey" json:"id"`
	TopicID   string    `json:"topic_id"`
	Protocol  string    `json:"protocol"`
	Endpoint  string    `json:"endpoint"`
	Status    string    `gorm:"default:confirmed" json:"status"`
	CreatedAt time.Time `json:"created_at"`
}

// ── API Gateway ───────────────────────────────────────────────────────────────

type APIGateway struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Description string    `json:"description"`
	Stage       string    `gorm:"default:prod" json:"stage"`
	CreatedAt   time.Time `json:"created_at"`
}

type APIRoute struct {
	ID                string    `gorm:"primaryKey" json:"id"`
	APIID             string    `json:"api_id"`
	Method            string    `json:"method"`
	Path              string    `json:"path"`
	IntegrationType   string    `json:"integration_type"`
	IntegrationTarget string    `json:"integration_target"`
	CreatedAt         time.Time `json:"created_at"`
}

// ── ElastiCache ───────────────────────────────────────────────────────────────

type CacheCluster struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Engine      string    `json:"engine"`
	NodeType    string    `gorm:"default:cache.t1.micro" json:"node_type"`
	NumNodes    int       `gorm:"default:1" json:"num_nodes"`
	Status      string    `gorm:"default:creating" json:"status"`
	ContainerID string    `json:"container_id"`
	HostPort    int       `json:"host_port"`
	Endpoint    string    `json:"endpoint"`
	CreatedAt   time.Time `json:"created_at"`
}

// ── Parameter Store ───────────────────────────────────────────────────────────

type SSMParameter struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	ParamType   string    `gorm:"default:String" json:"param_type"`
	Value       string    `json:"value"`
	Description string    `json:"description"`
	Version     int       `gorm:"default:1" json:"version"`
	CreatedAt   time.Time `json:"created_at"`
	UpdatedAt   time.Time `json:"updated_at"`
}

// ── ECS ───────────────────────────────────────────────────────────────────────

type ECSCluster struct {
	ID        string    `gorm:"primaryKey" json:"id"`
	Name      string    `gorm:"unique" json:"name"`
	Status    string    `gorm:"default:ACTIVE" json:"status"`
	CreatedAt time.Time `json:"created_at"`
}

type ECSTaskDefinition struct {
	ID        string    `gorm:"primaryKey" json:"id"`
	Family    string    `json:"family"`
	Revision  int       `gorm:"default:1" json:"revision"`
	CPU       string    `gorm:"default:256" json:"cpu"`
	Memory    string    `gorm:"default:512" json:"memory"`
	Image     string    `json:"image"`
	Command   string    `json:"command"`
	EnvVars   string    `json:"env_vars"`
	Status    string    `gorm:"default:ACTIVE" json:"status"`
	CreatedAt time.Time `json:"created_at"`
}

type ECSTask struct {
	ID          string     `gorm:"primaryKey" json:"id"`
	ClusterID   string     `json:"cluster_id"`
	TaskDefID   string     `json:"task_def_id"`
	Status      string     `gorm:"default:PENDING" json:"status"`
	ContainerID string     `json:"container_id"`
	LastStatus  string     `gorm:"default:PENDING" json:"last_status"`
	StartedAt   *time.Time `json:"started_at"`
	StoppedAt   *time.Time `json:"stopped_at"`
	StopCode    string     `json:"stop_code"`
	CreatedAt   time.Time  `json:"created_at"`
}

// ── EventBridge ───────────────────────────────────────────────────────────────

type EventBus struct {
	ID        string    `gorm:"primaryKey" json:"id"`
	Name      string    `gorm:"unique" json:"name"`
	CreatedAt time.Time `json:"created_at"`
}

type EventRule struct {
	ID                 string     `gorm:"primaryKey" json:"id"`
	BusID              string     `json:"bus_id"`
	Name               string     `json:"name"`
	State              string     `gorm:"default:ENABLED" json:"state"`
	RuleType           string     `gorm:"default:schedule" json:"rule_type"`
	ScheduleExpression string     `json:"schedule_expression"`
	EventPattern       string     `json:"event_pattern"`
	Description        string     `json:"description"`
	LastFiredAt        *time.Time `json:"last_fired_at"`
	CreatedAt          time.Time  `json:"created_at"`
}

type EventTarget struct {
	ID         string    `gorm:"primaryKey" json:"id"`
	RuleID     string    `json:"rule_id"`
	TargetType string    `json:"target_type"`
	TargetID   string    `json:"target_id"`
	InputJSON  string    `json:"input_json"`
	CreatedAt  time.Time `json:"created_at"`
}

// ── CloudFormation ────────────────────────────────────────────────────────────

type CFStack struct {
	ID           string    `gorm:"primaryKey" json:"id"`
	Name         string    `gorm:"unique" json:"name"`
	Status       string    `gorm:"default:CREATE_IN_PROGRESS" json:"status"`
	TemplateBody string    `json:"template_body"`
	Parameters   string    `json:"parameters"`
	Outputs      string    `json:"outputs"`
	CreatedAt    time.Time `json:"created_at"`
	UpdatedAt    time.Time `json:"updated_at"`
}

type CFStackResource struct {
	ID           uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	StackID      string    `json:"stack_id"`
	LogicalID    string    `json:"logical_id"`
	ResourceType string    `json:"resource_type"`
	PhysicalID   string    `json:"physical_id"`
	Status       string    `gorm:"default:CREATE_IN_PROGRESS" json:"status"`
	CreatedAt    time.Time `json:"created_at"`
}

// ── IAM ───────────────────────────────────────────────────────────────────────

type IAMUser struct {
	ID                  string    `gorm:"primaryKey" json:"id"`
	Username            string    `gorm:"unique" json:"username"`
	Email               string    `json:"email"`
	AccessKeyID         string    `gorm:"unique" json:"access_key_id"`
	SecretAccessKeyEnc  string    `json:"secret_access_key_enc"`
	Status              string    `gorm:"default:Active" json:"status"`
	CreatedAt           time.Time `json:"created_at"`
}

type IAMGroup struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Description string    `json:"description"`
	CreatedAt   time.Time `json:"created_at"`
}

type IAMRole struct {
	ID          string    `gorm:"primaryKey" json:"id"`
	Name        string    `gorm:"unique" json:"name"`
	Description string    `json:"description"`
	TrustPolicy string    `json:"trust_policy"`
	CreatedAt   time.Time `json:"created_at"`
}

type IAMPolicy struct {
	ID             string    `gorm:"primaryKey" json:"id"`
	Name           string    `gorm:"unique" json:"name"`
	Description    string    `json:"description"`
	PolicyDocument string    `json:"policy_document"`
	CreatedAt      time.Time `json:"created_at"`
}

type IAMAttachment struct {
	ID         uint   `gorm:"primaryKey;autoIncrement" json:"id"`
	EntityType string `json:"entity_type"`
	EntityID   string `json:"entity_id"`
	PolicyID   string `json:"policy_id"`
}

type IAMGroupMembership struct {
	ID      uint   `gorm:"primaryKey;autoIncrement" json:"id"`
	GroupID string `json:"group_id"`
	UserID  string `json:"user_id"`
}

// ── DynamoDB ──────────────────────────────────────────────────────────────────

type DynamoTable struct {
	ID               string    `gorm:"primaryKey" json:"id"`
	Name             string    `gorm:"unique" json:"name"`
	PartitionKey     string    `json:"partition_key"`
	PartitionKeyType string    `gorm:"default:S" json:"partition_key_type"`
	SortKey          string    `json:"sort_key"`
	SortKeyType      string    `json:"sort_key_type"`
	BillingMode      string    `gorm:"default:PAY_PER_REQUEST" json:"billing_mode"`
	ReadCapacity     int       `gorm:"default:5" json:"read_capacity"`
	WriteCapacity    int       `gorm:"default:5" json:"write_capacity"`
	Status           string    `gorm:"default:ACTIVE" json:"status"`
	ItemCount        int       `json:"item_count"`
	CreatedAt        time.Time `json:"created_at"`
}

type DynamoItem struct {
	ID         uint      `gorm:"primaryKey;autoIncrement" json:"id"`
	TableID    string    `json:"table_id"`
	PKValue    string    `json:"pk_value"`
	SKValue    string    `json:"sk_value"`
	Attributes string    `json:"attributes"` // JSON
	CreatedAt  time.Time `json:"created_at"`
	UpdatedAt  time.Time `json:"updated_at"`
}

// ── Step Functions ────────────────────────────────────────────────────────────

type SFStateMachine struct {
	ID         string    `gorm:"primaryKey" json:"id"`
	Name       string    `gorm:"unique" json:"name"`
	Definition string    `json:"definition"`
	Status     string    `gorm:"default:ACTIVE" json:"status"`
	CreatedAt  time.Time `json:"created_at"`
}

type SFExecution struct {
	ID             string     `gorm:"primaryKey" json:"id"`
	StateMachineID string     `json:"state_machine_id"`
	Status         string     `gorm:"default:RUNNING" json:"status"`
	InputJSON      string     `json:"input_json"`
	OutputJSON     string     `json:"output_json"`
	CurrentState   string     `json:"current_state"`
	ExecutionLog   string     `json:"execution_log"`
	StartedAt      time.Time  `json:"started_at"`
	StoppedAt      *time.Time `json:"stopped_at"`
}
