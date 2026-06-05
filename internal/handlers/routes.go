package handlers

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/gorilla/websocket"
	"github.com/shirou/gopsutil/v4/cpu"
	"github.com/shirou/gopsutil/v4/disk"
	"github.com/shirou/gopsutil/v4/mem"

	"github.com/PrakharKachoriya/LocalCloud/internal/config"
	"github.com/PrakharKachoriya/LocalCloud/internal/db"
	"github.com/PrakharKachoriya/LocalCloud/internal/services"
)

// ── globals ───────────────────────────────────────────────────────────────────

var (
	dataDir     string
	hostDataDir string

	cpuHistoryMu sync.Mutex
	cpuHistory   [20]float64
	cpuHistIdx   int
)

var wsUpgrader = websocket.Upgrader{
	CheckOrigin: func(r *http.Request) bool { return true },
}

// ── runtime map ───────────────────────────────────────────────────────────────

var runtimes = map[string]struct {
	Image string
	File  string
	Cmd   []string
}{
	"python3.11": {"python:3.11-slim", "handler.py", []string{"python", "/handler/handler.py"}},
	"python3.9":  {"python:3.9-slim", "handler.py", []string{"python", "/handler/handler.py"}},
	"nodejs18":   {"node:18-alpine", "handler.js", []string{"node", "/handler/handler.js"}},
	"bash":       {"alpine:3.19", "handler.sh", []string{"sh", "/handler/handler.sh"}},
}

// ── instance type table ───────────────────────────────────────────────────────

type instanceSpec struct {
	PriceHr float64
	CPU     float64
	MemMB   int
}

var instanceTypes = map[string]instanceSpec{
	"t1.nano":   {0.0015, 0.1, 128},
	"t1.micro":  {0.0058, 0.25, 256},
	"t1.small":  {0.023, 0.5, 512},
	"t1.medium": {0.046, 1.0, 1024},
	"t1.large":  {0.093, 2.0, 2048},
	"t1.xlarge": {0.186, 4.0, 4096},
}

var rdsPricing = map[string]float64{
	"db.t1.micro":  0.017,
	"db.t1.small":  0.034,
	"db.t1.medium": 0.068,
	"db.t1.large":  0.136,
}

// ── init ──────────────────────────────────────────────────────────────────────

func InitServices(cfg *config.Config) {
	dataDir = cfg.DataDir
	hostDataDir = cfg.HostDataDir
	services.SetKeyFile(filepath.Join(cfg.DataDir, ".enc_key"))
}

// ── activity helper ──────────────────────────────────────────────────────────

func logActivity(service, action, resourceID, resourceName, status, message string) {
	db.DB.Create(&db.ActivityLog{
		Service:      service,
		Action:       action,
		ResourceID:   resourceID,
		ResourceName: resourceName,
		Status:       status,
		Message:      message,
		CreatedAt:    services.Now(),
	})
}

// ── RegisterRoutes ────────────────────────────────────────────────────────────

func RegisterRoutes(api *gin.RouterGroup, cfg *config.Config) {
	// Dashboard
	api.GET("/host-metrics", hostMetrics)

	// Compute
	api.GET("/instances", listInstances)
	api.POST("/instances", launchInstance)
	api.POST("/instances/:id/start", startInstance)
	api.POST("/instances/:id/stop", stopInstance)
	api.DELETE("/instances/:id/terminate", terminateInstance)

	// Storage
	api.GET("/buckets", listBuckets)
	api.POST("/buckets", createBucket)
	api.DELETE("/buckets/:id", deleteBucket)

	// Networking
	api.GET("/vpcs", listVPCs)
	api.GET("/security-groups", listSecurityGroups)

	// Load Balancers
	api.GET("/loadbalancers", listLBs)
	api.POST("/loadbalancers", createLB)
	api.DELETE("/loadbalancers/:id", deleteLB)

	// DNS
	api.GET("/dns/zones", listZones)
	api.POST("/dns/zones", createZone)
	api.GET("/dns/zones/:id/records", listRecords)
	api.POST("/dns/zones/:id/records", addRecord)
	api.DELETE("/dns/records/:id", deleteRecord)

	// Secrets
	api.GET("/secrets", listSecrets)
	api.POST("/secrets", createSecret)
	api.GET("/secrets/:id", getSecret)
	api.DELETE("/secrets/:id", deleteSecret)

	// Lambda
	api.GET("/lambda/functions", listFunctions)
	api.POST("/lambda/functions", createFunction)
	api.DELETE("/lambda/functions/:id", deleteFunction)
	api.POST("/lambda/functions/:id/invoke", invokeFunction)
	api.GET("/lambda/invocations/:id", getInvocation)

	// SQS
	api.GET("/sqs/queues", listQueues)
	api.POST("/sqs/queues", createQueue)
	api.DELETE("/sqs/queues/:id", deleteQueue)
	api.POST("/sqs/queues/:id/messages", sendMessage)
	api.POST("/sqs/queues/:id/receive", receiveMessages)
	api.POST("/sqs/messages/delete", deleteSQSMessage)
	api.DELETE("/sqs/queues/:id/messages", purgeQueue)

	// SNS
	api.GET("/sns/topics", listTopics)
	api.POST("/sns/topics", createTopic)
	api.DELETE("/sns/topics/:id", deleteTopic)
	api.POST("/sns/topics/:id/subscribe", subscribe)
	api.DELETE("/sns/subscriptions/:id", unsubscribe)
	api.POST("/sns/topics/:id/publish", publishTopic)

	// API Gateway
	api.GET("/apigateway/gateways", listGateways)
	api.POST("/apigateway/gateways", createGateway)
	api.DELETE("/apigateway/gateways/:id", deleteGateway)
	api.GET("/apigateway/gateways/:id/routes", listRoutes)
	api.POST("/apigateway/gateways/:id/routes", addRoute)
	api.DELETE("/apigateway/routes/:id", deleteRoute)
	api.GET("/apigateway/invoke/:api_id/:stage/*path", invokeGateway)
	api.POST("/apigateway/invoke/:api_id/:stage/*path", invokeGateway)

	// RDS
	api.GET("/rds/instances", listRDS)
	api.POST("/rds/instances", createRDS)
	api.DELETE("/rds/instances/:id", deleteRDS)

	// ElastiCache
	api.GET("/elasticache/clusters", listCacheClusters)
	api.POST("/elasticache/clusters", createCacheCluster)
	api.DELETE("/elasticache/clusters/:id", deleteCacheCluster)

	// IAM
	api.GET("/iam/users", listIAMUsers)
	api.POST("/iam/users", createIAMUser)
	api.DELETE("/iam/users/:id", deleteIAMUser)
	api.POST("/iam/users/:id/rotate-keys", rotateKeys)
	api.GET("/iam/groups", listIAMGroups)
	api.POST("/iam/groups", createIAMGroup)
	api.GET("/iam/roles", listIAMRoles)
	api.POST("/iam/roles", createIAMRole)
	api.GET("/iam/policies", listIAMPolicies)
	api.POST("/iam/policies", createIAMPolicy)
	api.DELETE("/iam/policies/:id", deleteIAMPolicy)
	api.POST("/iam/attach-policy", attachPolicy)
	api.DELETE("/iam/attachments/:id", detachPolicy)
	api.GET("/iam/users/:id/attachments", listUserAttachments)

	// Parameter Store
	api.GET("/paramstore/parameters", listParameters)
	api.POST("/paramstore/parameters", putParameter)
	api.GET("/paramstore/value/*name", getParameterValue)
	api.DELETE("/paramstore/parameters/*name", deleteParameter)
	api.GET("/paramstore/by-path", getParametersByPath)

	// DynamoDB
	api.GET("/dynamodb/tables", listDynamoTables)
	api.POST("/dynamodb/tables", createDynamoTable)
	api.DELETE("/dynamodb/tables/:id", deleteDynamoTable)
	api.GET("/dynamodb/tables/:id/items", scanDynamoItems)
	api.POST("/dynamodb/tables/:id/items", putDynamoItem)
	api.POST("/dynamodb/tables/:id/query", queryDynamo)
	api.POST("/dynamodb/tables/:id/scan", scanDynamo)
	api.POST("/dynamodb/tables/:id/delete-item", deleteDynamoItem)

	// ECS
	api.GET("/ecs/clusters", listECSClusters)
	api.POST("/ecs/clusters", createECSCluster)
	api.DELETE("/ecs/clusters/:id", deleteECSCluster)
	api.GET("/ecs/task-definitions", listTaskDefs)
	api.POST("/ecs/task-definitions", registerTaskDef)
	api.DELETE("/ecs/task-definitions/:id", deregisterTaskDef)
	api.POST("/ecs/clusters/:id/run-task", runECSTask)
	api.POST("/ecs/tasks/:id/stop", stopECSTask)
	api.GET("/ecs/clusters/:id/tasks", listClusterTasks)

	// EventBridge
	api.GET("/eventbridge/buses", listBuses)
	api.POST("/eventbridge/buses", createBus)
	api.DELETE("/eventbridge/buses/:id", deleteBus)
	api.GET("/eventbridge/buses/:id/rules", listRules)
	api.POST("/eventbridge/buses/:id/rules", createRule)
	api.DELETE("/eventbridge/rules/:id", deleteRule)
	api.POST("/eventbridge/rules/:id/targets", addTarget)
	api.DELETE("/eventbridge/targets/:id", removeTarget)
	api.POST("/eventbridge/buses/:id/events", putEvent)
	api.POST("/eventbridge/rules/:id/toggle", toggleRule)

	// Step Functions
	api.GET("/stepfunctions/state-machines", listStateMachines)
	api.POST("/stepfunctions/state-machines", createStateMachine)
	api.DELETE("/stepfunctions/state-machines/:id", deleteStateMachine)
	api.GET("/stepfunctions/state-machines/:id/executions", listExecutions)
	api.POST("/stepfunctions/state-machines/:id/executions", startExecution)
	api.GET("/stepfunctions/executions/:id", getExecution)
	api.POST("/stepfunctions/executions/:id/stop", stopExecution)

	// CloudFormation
	api.GET("/cloudformation/stacks", listStacks)
	api.POST("/cloudformation/stacks", createStack)
	api.DELETE("/cloudformation/stacks/:id", deleteStack)
	api.GET("/cloudformation/stacks/:id", describeStack)

	// CloudWatch
	api.GET("/cloudwatch/metrics/:resource_id", getMetrics)

	// Cost
	api.GET("/cost/breakdown", costBreakdown)

	// Activity
	api.GET("/activity", listActivity)
}

// ── Dashboard ─────────────────────────────────────────────────────────────────

func hostMetrics(c *gin.Context) {
	cpuPcts, err := cpu.Percent(200*time.Millisecond, false)
	cpuPct := 0.0
	if err == nil && len(cpuPcts) > 0 {
		cpuPct = cpuPcts[0]
	}

	cpuHistoryMu.Lock()
	cpuHistory[cpuHistIdx%20] = cpuPct
	cpuHistIdx++
	snapshot := cpuHistory
	cpuHistoryMu.Unlock()

	vm, _ := mem.VirtualMemory()
	du, _ := disk.Usage("/")

	memPct, memUsed, memTotal := 0.0, uint64(0), uint64(0)
	diskPct, diskUsed, diskTotal := 0.0, uint64(0), uint64(0)
	if vm != nil {
		memPct = vm.UsedPercent
		memUsed = vm.Used
		memTotal = vm.Total
	}
	if du != nil {
		diskPct = du.UsedPercent
		diskUsed = du.Used
		diskTotal = du.Total
	}

	c.JSON(http.StatusOK, gin.H{
		"cpu_pct":    cpuPct,
		"cpu_history": snapshot,
		"mem_pct":    memPct,
		"mem_used":   memUsed,
		"mem_total":  memTotal,
		"disk_pct":   diskPct,
		"disk_used":  diskUsed,
		"disk_total": diskTotal,
	})
}

// ── Compute ───────────────────────────────────────────────────────────────────

func listInstances(c *gin.Context) {
	var instances []db.Instance
	db.DB.Where("status != ?", "terminated").Find(&instances)
	c.JSON(http.StatusOK, instances)
}

func launchInstance(c *gin.Context) {
	var body struct {
		Name         string `json:"name"`
		InstanceType string `json:"instance_type"`
		Image        string `json:"image"`
		ImageName    string `json:"image_name"`
		VPCID        string `json:"vpc_id"`
		KeyPair      string `json:"key_pair"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.Image == "" {
		body.Image = "ubuntu:22.04"
	}
	spec := instanceTypes[body.InstanceType]
	if spec.MemMB == 0 {
		spec = instanceTypes["t1.micro"]
	}

	inst := db.Instance{
		ID:           services.GenID("i"),
		Name:         body.Name,
		InstanceType: body.InstanceType,
		Image:        body.Image,
		ImageName:    body.ImageName,
		Status:       "pending",
		VPCID:        body.VPCID,
		KeyPair:      body.KeyPair,
		CreatedAt:    services.Now(),
	}
	if err := db.DB.Create(&inst).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("EC2", "LaunchInstance", inst.ID, inst.Name, "success", "Instance launched")

	go func() {
		args := []string{
			"run", "-d",
			"--name", "lc-" + inst.ID,
			fmt.Sprintf("--memory=%dm", spec.MemMB),
			fmt.Sprintf("--cpus=%.2f", spec.CPU),
			inst.Image,
		}
		out, err := exec.Command("docker", args...).CombinedOutput()
		now := services.Now()
		if err != nil {
			db.DB.Model(&inst).Updates(map[string]interface{}{"status": "error", "container_id": string(out)})
			return
		}
		cid := strings.TrimSpace(string(out))
		db.DB.Model(&inst).Updates(map[string]interface{}{
			"status":       "running",
			"container_id": cid,
			"launched_at":  now,
		})
	}()

	c.JSON(http.StatusCreated, inst)
}

func startInstance(c *gin.Context) {
	id := c.Param("id")
	var inst db.Instance
	if err := db.DB.First(&inst, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "start", "lc-"+id).Run()
	db.DB.Model(&inst).Update("status", "running")
	c.JSON(http.StatusOK, gin.H{"status": "running"})
}

func stopInstance(c *gin.Context) {
	id := c.Param("id")
	var inst db.Instance
	if err := db.DB.First(&inst, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "stop", "lc-"+id).Run()
	now := services.Now()
	db.DB.Model(&inst).Updates(map[string]interface{}{"status": "stopped", "stopped_at": now})
	c.JSON(http.StatusOK, gin.H{"status": "stopped"})
}

func terminateInstance(c *gin.Context) {
	id := c.Param("id")
	var inst db.Instance
	if err := db.DB.First(&inst, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "rm", "-f", "lc-"+id).Run()
	db.DB.Model(&inst).Update("status", "terminated")
	logActivity("EC2", "TerminateInstance", inst.ID, inst.Name, "success", "Instance terminated")
	c.JSON(http.StatusOK, gin.H{"status": "terminated"})
}

// ── Storage ───────────────────────────────────────────────────────────────────

func listBuckets(c *gin.Context) {
	var buckets []db.Bucket
	db.DB.Find(&buckets)
	c.JSON(http.StatusOK, buckets)
}

func createBucket(c *gin.Context) {
	var body struct {
		Name     string `json:"name"`
		Region   string `json:"region"`
		IsPublic bool   `json:"is_public"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	bucket := db.Bucket{
		ID:        services.GenID("bkt"),
		Name:      body.Name,
		Region:    body.Region,
		IsPublic:  body.IsPublic,
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&bucket).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	os.MkdirAll(filepath.Join(dataDir, "buckets", body.Name), 0755)
	logActivity("S3", "CreateBucket", bucket.ID, bucket.Name, "success", "Bucket created")
	c.JSON(http.StatusCreated, bucket)
}

func deleteBucket(c *gin.Context) {
	id := c.Param("id")
	var bucket db.Bucket
	if err := db.DB.First(&bucket, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("bucket_id = ?", id).Delete(&db.BucketObject{})
	db.DB.Delete(&bucket)
	os.RemoveAll(filepath.Join(dataDir, "buckets", bucket.Name))
	logActivity("S3", "DeleteBucket", bucket.ID, bucket.Name, "success", "Bucket deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── Networking ────────────────────────────────────────────────────────────────

func listVPCs(c *gin.Context) {
	var vpcs []db.VPC
	db.DB.Find(&vpcs)
	c.JSON(http.StatusOK, vpcs)
}

func listSecurityGroups(c *gin.Context) {
	var sgs []db.SecurityGroup
	db.DB.Find(&sgs)
	c.JSON(http.StatusOK, sgs)
}

// ── Load Balancers ────────────────────────────────────────────────────────────

func listLBs(c *gin.Context) {
	var lbs []db.LoadBalancer
	db.DB.Find(&lbs)
	c.JSON(http.StatusOK, lbs)
}

func createLB(c *gin.Context) {
	var body struct {
		Name      string `json:"name"`
		Algorithm string `json:"algorithm"`
		Scheme    string `json:"scheme"`
		VPCID     string `json:"vpc_id"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	lb := db.LoadBalancer{
		ID:        services.GenID("lb"),
		Name:      body.Name,
		Algorithm: body.Algorithm,
		Scheme:    body.Scheme,
		VPCID:     body.VPCID,
		Status:    "active",
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&lb).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("ELB", "CreateLoadBalancer", lb.ID, lb.Name, "success", "Load balancer created")
	c.JSON(http.StatusCreated, lb)
}

func deleteLB(c *gin.Context) {
	id := c.Param("id")
	var lb db.LoadBalancer
	if err := db.DB.First(&lb, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Delete(&lb)
	logActivity("ELB", "DeleteLoadBalancer", lb.ID, lb.Name, "success", "Load balancer deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── DNS ───────────────────────────────────────────────────────────────────────

func listZones(c *gin.Context) {
	var zones []db.DNSZone
	db.DB.Find(&zones)
	c.JSON(http.StatusOK, zones)
}

func createZone(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Description string `json:"description"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	zone := db.DNSZone{
		ID:          services.GenID("zone"),
		Name:        body.Name,
		Description: body.Description,
		CreatedAt:   services.Now(),
	}
	if err := db.DB.Create(&zone).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("Route53", "CreateHostedZone", zone.ID, zone.Name, "success", "DNS zone created")
	c.JSON(http.StatusCreated, zone)
}

func listRecords(c *gin.Context) {
	id := c.Param("id")
	var records []db.DNSRecord
	db.DB.Where("zone_id = ?", id).Find(&records)
	c.JSON(http.StatusOK, records)
}

func addRecord(c *gin.Context) {
	zoneID := c.Param("id")
	var body struct {
		Name       string `json:"name"`
		RecordType string `json:"record_type"`
		Value      string `json:"value"`
		TTL        int    `json:"ttl"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.TTL == 0 {
		body.TTL = 300
	}
	record := db.DNSRecord{
		ID:         services.GenID("rec"),
		ZoneID:     zoneID,
		Name:       body.Name,
		RecordType: body.RecordType,
		Value:      body.Value,
		TTL:        body.TTL,
		CreatedAt:  services.Now(),
	}
	if err := db.DB.Create(&record).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, record)
}

func deleteRecord(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.DNSRecord{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── Secrets ───────────────────────────────────────────────────────────────────

func listSecrets(c *gin.Context) {
	var secrets []db.Secret
	db.DB.Find(&secrets)
	c.JSON(http.StatusOK, secrets)
}

func createSecret(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Value       string `json:"value"`
		Description string `json:"description"`
		Tags        string `json:"tags"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	enc, err := services.Encrypt(body.Value)
	if err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": "encryption failed"})
		return
	}
	secret := db.Secret{
		ID:             services.GenID("sec"),
		Name:           body.Name,
		Description:    body.Description,
		ValueEncrypted: enc,
		Version:        1,
		Tags:           body.Tags,
		CreatedAt:      services.Now(),
		UpdatedAt:      services.Now(),
	}
	if err := db.DB.Create(&secret).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("SecretsManager", "CreateSecret", secret.ID, secret.Name, "success", "Secret created")
	c.JSON(http.StatusCreated, secret)
}

func getSecret(c *gin.Context) {
	id := c.Param("id")
	var secret db.Secret
	if err := db.DB.First(&secret, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	decrypted, _ := services.Decrypt(secret.ValueEncrypted)
	c.JSON(http.StatusOK, gin.H{
		"id":          secret.ID,
		"name":        secret.Name,
		"description": secret.Description,
		"value":       decrypted,
		"version":     secret.Version,
		"tags":        secret.Tags,
		"created_at":  secret.CreatedAt,
		"updated_at":  secret.UpdatedAt,
	})
}

func deleteSecret(c *gin.Context) {
	id := c.Param("id")
	var secret db.Secret
	if err := db.DB.First(&secret, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Delete(&secret)
	logActivity("SecretsManager", "DeleteSecret", secret.ID, secret.Name, "success", "Secret deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── Lambda ────────────────────────────────────────────────────────────────────

func listFunctions(c *gin.Context) {
	var fns []db.LambdaFunction
	db.DB.Find(&fns)
	c.JSON(http.StatusOK, fns)
}

func createFunction(c *gin.Context) {
	var body struct {
		Name        string            `json:"name"`
		Runtime     string            `json:"runtime"`
		Code        string            `json:"code"`
		Description string            `json:"description"`
		Timeout     int               `json:"timeout"`
		MemoryMB    int               `json:"memory_mb"`
		EnvVars     map[string]string `json:"env_vars"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.Timeout == 0 {
		body.Timeout = 30
	}
	if body.MemoryMB == 0 {
		body.MemoryMB = 128
	}
	fn := db.LambdaFunction{
		ID:          services.GenID("fn"),
		Name:        body.Name,
		Runtime:     body.Runtime,
		Code:        body.Code,
		Description: body.Description,
		Timeout:     body.Timeout,
		MemoryMB:    body.MemoryMB,
		EnvVars:     services.MarshalJSON(body.EnvVars),
		Status:      "active",
		CreatedAt:   services.Now(),
		UpdatedAt:   services.Now(),
	}
	if err := db.DB.Create(&fn).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("Lambda", "CreateFunction", fn.ID, fn.Name, "success", "Function created")
	c.JSON(http.StatusCreated, fn)
}

func deleteFunction(c *gin.Context) {
	id := c.Param("id")
	var fn db.LambdaFunction
	if err := db.DB.First(&fn, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Delete(&fn)
	logActivity("Lambda", "DeleteFunction", fn.ID, fn.Name, "success", "Function deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func invokeFunction(c *gin.Context) {
	id := c.Param("id")
	var fn db.LambdaFunction
	if err := db.DB.First(&fn, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}

	var payload map[string]interface{}
	c.ShouldBindJSON(&payload)

	inv := db.LambdaInvocation{
		FunctionID: fn.ID,
		Status:     "running",
		InvokedAt:  services.Now(),
	}
	db.DB.Create(&inv)

	go runLambdaInvocation(&fn, &inv, payload)

	c.JSON(http.StatusAccepted, gin.H{"invocation_id": inv.ID})
}

func runLambdaInvocation(fn *db.LambdaFunction, inv *db.LambdaInvocation, payload map[string]interface{}) {
	rt, ok := runtimes[fn.Runtime]
	if !ok {
		exitCode := 1
		db.DB.Model(inv).Updates(map[string]interface{}{
			"status":    "error",
			"logs":      "unsupported runtime: " + fn.Runtime,
			"exit_code": &exitCode,
		})
		return
	}

	invDir := filepath.Join(dataDir, "lambda", fmt.Sprintf("inv-%d", inv.ID))
	os.MkdirAll(invDir, 0755)
	os.WriteFile(filepath.Join(invDir, rt.File), []byte(fn.Code), 0644)

	payloadJSON, _ := json.Marshal(payload)
	os.WriteFile(filepath.Join(invDir, "event.json"), payloadJSON, 0644)

	hostInvDir := filepath.Join(hostDataDir, "lambda", fmt.Sprintf("inv-%d", inv.ID))

	var envVars map[string]string
	services.UnmarshalJSON(fn.EnvVars, &envVars)

	args := []string{
		"run", "--rm",
		fmt.Sprintf("--memory=%dm", fn.MemoryMB),
		"-v", hostInvDir + ":/handler",
	}
	for k, v := range envVars {
		args = append(args, "-e", k+"="+v)
	}
	args = append(args, rt.Image)
	args = append(args, rt.Cmd...)

	start := time.Now()
	ctx, cancel := context.WithTimeout(context.Background(), time.Duration(fn.Timeout)*time.Second)
	defer cancel()

	cmd := exec.CommandContext(ctx, "docker", args...)
	out, err := cmd.CombinedOutput()
	durMS := int(time.Since(start).Milliseconds())

	status := "success"
	exitCode := 0
	if err != nil {
		status = "error"
		exitCode = 1
		if exitErr, ok := err.(*exec.ExitError); ok {
			exitCode = exitErr.ExitCode()
		}
	}

	db.DB.Model(inv).Updates(map[string]interface{}{
		"status":      status,
		"logs":        string(out),
		"duration_ms": durMS,
		"exit_code":   &exitCode,
	})
	db.DB.Model(&db.LambdaFunction{}).Where("id = ?", fn.ID).
		UpdateColumn("invocation_count", db.DB.Raw("invocation_count + 1"))
}

func getInvocation(c *gin.Context) {
	id := c.Param("id")
	var inv db.LambdaInvocation
	if err := db.DB.First(&inv, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	c.JSON(http.StatusOK, inv)
}

// ── SQS ───────────────────────────────────────────────────────────────────────

func listQueues(c *gin.Context) {
	var queues []db.SQSQueue
	db.DB.Find(&queues)
	c.JSON(http.StatusOK, queues)
}

func createQueue(c *gin.Context) {
	var body struct {
		Name              string `json:"name"`
		VisibilityTimeout int    `json:"visibility_timeout"`
		MessageRetention  int    `json:"message_retention"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.VisibilityTimeout == 0 {
		body.VisibilityTimeout = 30
	}
	if body.MessageRetention == 0 {
		body.MessageRetention = 86400
	}
	q := db.SQSQueue{
		ID:                services.GenID("sqs"),
		Name:              body.Name,
		VisibilityTimeout: body.VisibilityTimeout,
		MessageRetention:  body.MessageRetention,
		MaxMessageSize:    262144,
		CreatedAt:         services.Now(),
	}
	if err := db.DB.Create(&q).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("SQS", "CreateQueue", q.ID, q.Name, "success", "Queue created")
	c.JSON(http.StatusCreated, q)
}

func deleteQueue(c *gin.Context) {
	id := c.Param("id")
	var q db.SQSQueue
	if err := db.DB.First(&q, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("queue_id = ?", id).Delete(&db.SQSMessage{})
	db.DB.Delete(&q)
	logActivity("SQS", "DeleteQueue", q.ID, q.Name, "success", "Queue deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func sendMessage(c *gin.Context) {
	queueID := c.Param("id")
	var body struct {
		Body string `json:"body"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	msg := db.SQSMessage{
		QueueID:   queueID,
		MessageID: services.GenID("msg"),
		Body:      body.Body,
		SentAt:    services.Now(),
	}
	db.DB.Create(&msg)
	c.JSON(http.StatusCreated, gin.H{"message_id": msg.MessageID})
}

func receiveMessages(c *gin.Context) {
	queueID := c.Param("id")
	var body struct {
		MaxMessages int `json:"max_messages"`
	}
	c.ShouldBindJSON(&body)
	if body.MaxMessages == 0 {
		body.MaxMessages = 1
	}

	var q db.SQSQueue
	if err := db.DB.First(&q, "id = ?", queueID).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}

	now := services.Now()
	var msgs []db.SQSMessage
	db.DB.Where("queue_id = ? AND is_deleted = false AND (visible_after IS NULL OR visible_after <= ?)", queueID, now).
		Limit(body.MaxMessages).Find(&msgs)

	visibleAfter := now.Add(time.Duration(q.VisibilityTimeout) * time.Second)
	for i := range msgs {
		handle := services.GenID("rh")
		msgs[i].ReceiptHandle = handle
		msgs[i].ReceiveCount++
		msgs[i].VisibleAfter = &visibleAfter
		db.DB.Save(&msgs[i])
	}
	c.JSON(http.StatusOK, msgs)
}

func deleteSQSMessage(c *gin.Context) {
	var body struct {
		QueueID       string `json:"queue_id"`
		ReceiptHandle string `json:"receipt_handle"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	db.DB.Model(&db.SQSMessage{}).
		Where("queue_id = ? AND receipt_handle = ?", body.QueueID, body.ReceiptHandle).
		Update("is_deleted", true)
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func purgeQueue(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("queue_id = ?", id).Delete(&db.SQSMessage{})
	c.JSON(http.StatusOK, gin.H{"purged": true})
}

// ── SNS ───────────────────────────────────────────────────────────────────────

func listTopics(c *gin.Context) {
	var topics []db.SNSTopic
	db.DB.Find(&topics)
	c.JSON(http.StatusOK, topics)
}

func createTopic(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		DisplayName string `json:"display_name"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	topic := db.SNSTopic{
		ID:          services.GenID("sns"),
		Name:        body.Name,
		DisplayName: body.DisplayName,
		CreatedAt:   services.Now(),
	}
	if err := db.DB.Create(&topic).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("SNS", "CreateTopic", topic.ID, topic.Name, "success", "Topic created")
	c.JSON(http.StatusCreated, topic)
}

func deleteTopic(c *gin.Context) {
	id := c.Param("id")
	var topic db.SNSTopic
	if err := db.DB.First(&topic, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("topic_id = ?", id).Delete(&db.SNSSubscription{})
	db.DB.Delete(&topic)
	logActivity("SNS", "DeleteTopic", topic.ID, topic.Name, "success", "Topic deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func subscribe(c *gin.Context) {
	topicID := c.Param("id")
	var body struct {
		Protocol string `json:"protocol"`
		Endpoint string `json:"endpoint"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	sub := db.SNSSubscription{
		ID:        services.GenID("sub"),
		TopicID:   topicID,
		Protocol:  body.Protocol,
		Endpoint:  body.Endpoint,
		Status:    "confirmed",
		CreatedAt: services.Now(),
	}
	db.DB.Create(&sub)
	c.JSON(http.StatusCreated, sub)
}

func unsubscribe(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.SNSSubscription{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func publishTopic(c *gin.Context) {
	topicID := c.Param("id")
	var body struct {
		Message  string `json:"message"`
		Subject  string `json:"subject"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	var subs []db.SNSSubscription
	db.DB.Where("topic_id = ? AND status = ?", topicID, "confirmed").Find(&subs)

	for _, sub := range subs {
		switch sub.Protocol {
		case "sqs":
			msg := db.SQSMessage{
				QueueID:   sub.Endpoint,
				MessageID: services.GenID("msg"),
				Body:      body.Message,
				SentAt:    services.Now(),
			}
			db.DB.Create(&msg)
		case "http", "https":
			go func(endpoint, msg string) {
				payload, _ := json.Marshal(map[string]string{"Message": msg, "Subject": body.Subject})
				resp, err := http.Post(endpoint, "application/json", bytes.NewReader(payload))
				if err == nil {
					resp.Body.Close()
				}
			}(sub.Endpoint, body.Message)
		}
	}

	c.JSON(http.StatusOK, gin.H{"message_id": services.GenID("pub"), "subscribers": len(subs)})
}

// ── API Gateway ───────────────────────────────────────────────────────────────

func listGateways(c *gin.Context) {
	var gws []db.APIGateway
	db.DB.Find(&gws)
	c.JSON(http.StatusOK, gws)
}

func createGateway(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Description string `json:"description"`
		Stage       string `json:"stage"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.Stage == "" {
		body.Stage = "prod"
	}
	gw := db.APIGateway{
		ID:          services.GenID("apigw"),
		Name:        body.Name,
		Description: body.Description,
		Stage:       body.Stage,
		CreatedAt:   services.Now(),
	}
	if err := db.DB.Create(&gw).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("APIGateway", "CreateGateway", gw.ID, gw.Name, "success", "Gateway created")
	c.JSON(http.StatusCreated, gw)
}

func deleteGateway(c *gin.Context) {
	id := c.Param("id")
	var gw db.APIGateway
	if err := db.DB.First(&gw, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("api_id = ?", id).Delete(&db.APIRoute{})
	db.DB.Delete(&gw)
	logActivity("APIGateway", "DeleteGateway", gw.ID, gw.Name, "success", "Gateway deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func listRoutes(c *gin.Context) {
	id := c.Param("id")
	var routes []db.APIRoute
	db.DB.Where("api_id = ?", id).Find(&routes)
	c.JSON(http.StatusOK, routes)
}

func addRoute(c *gin.Context) {
	apiID := c.Param("id")
	var body struct {
		Method            string `json:"method"`
		Path              string `json:"path"`
		IntegrationType   string `json:"integration_type"`
		IntegrationTarget string `json:"integration_target"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	route := db.APIRoute{
		ID:                services.GenID("rt"),
		APIID:             apiID,
		Method:            body.Method,
		Path:              body.Path,
		IntegrationType:   body.IntegrationType,
		IntegrationTarget: body.IntegrationTarget,
		CreatedAt:         services.Now(),
	}
	db.DB.Create(&route)
	c.JSON(http.StatusCreated, route)
}

func deleteRoute(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.APIRoute{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func invokeGateway(c *gin.Context) {
	apiID := c.Param("api_id")
	path := c.Param("path")
	method := c.Request.Method

	var routes []db.APIRoute
	db.DB.Where("api_id = ?", apiID).Find(&routes)

	var matched *db.APIRoute
	for i := range routes {
		if routes[i].Path == path && (routes[i].Method == method || routes[i].Method == "ANY") {
			matched = &routes[i]
			break
		}
	}
	if matched == nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "no matching route"})
		return
	}

	bodyBytes, _ := io.ReadAll(c.Request.Body)
	var payload map[string]interface{}
	json.Unmarshal(bodyBytes, &payload)

	switch matched.IntegrationType {
	case "lambda":
		var fn db.LambdaFunction
		if err := db.DB.First(&fn, "id = ?", matched.IntegrationTarget).Error; err != nil {
			c.JSON(http.StatusBadGateway, gin.H{"error": "lambda not found"})
			return
		}
		inv := db.LambdaInvocation{
			FunctionID: fn.ID,
			Status:     "running",
			InvokedAt:  services.Now(),
		}
		db.DB.Create(&inv)
		runLambdaInvocation(&fn, &inv, payload)
		db.DB.First(&inv, inv.ID)
		c.JSON(http.StatusOK, gin.H{
			"status_code": 200,
			"body":        inv.Logs,
			"exit_code":   inv.ExitCode,
		})
	case "http":
		resp, err := http.NewRequest(method, matched.IntegrationTarget, bytes.NewReader(bodyBytes))
		if err != nil {
			c.JSON(http.StatusBadGateway, gin.H{"error": err.Error()})
			return
		}
		client := &http.Client{Timeout: 30 * time.Second}
		res, err := client.Do(resp)
		if err != nil {
			c.JSON(http.StatusBadGateway, gin.H{"error": err.Error()})
			return
		}
		defer res.Body.Close()
		resBody, _ := io.ReadAll(res.Body)
		c.JSON(http.StatusOK, gin.H{
			"status_code": res.StatusCode,
			"body":        string(resBody),
		})
	default:
		c.JSON(http.StatusOK, gin.H{"status_code": 200, "body": "mock response"})
	}
}

// ── RDS ───────────────────────────────────────────────────────────────────────

func listRDS(c *gin.Context) {
	var instances []db.RDSInstance
	db.DB.Find(&instances)
	c.JSON(http.StatusOK, instances)
}

func createRDS(c *gin.Context) {
	var body struct {
		Name           string `json:"name"`
		Engine         string `json:"engine"`
		EngineVersion  string `json:"engine_version"`
		InstanceClass  string `json:"instance_class"`
		DBName         string `json:"db_name"`
		MasterUsername string `json:"master_username"`
		MasterPassword string `json:"master_password"`
		StorageGB      int    `json:"storage_gb"`
		VPCID          string `json:"vpc_id"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.InstanceClass == "" {
		body.InstanceClass = "db.t1.micro"
	}
	if body.StorageGB == 0 {
		body.StorageGB = 20
	}
	encPwd, _ := services.Encrypt(body.MasterPassword)
	inst := db.RDSInstance{
		ID:                services.GenID("rds"),
		Name:              body.Name,
		Engine:            body.Engine,
		EngineVersion:     body.EngineVersion,
		InstanceClass:     body.InstanceClass,
		DBName:            body.DBName,
		MasterUsername:    body.MasterUsername,
		MasterPasswordEnc: encPwd,
		StorageGB:         body.StorageGB,
		VPCID:             body.VPCID,
		Status:            "creating",
		CreatedAt:         services.Now(),
	}
	if err := db.DB.Create(&inst).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("RDS", "CreateDBInstance", inst.ID, inst.Name, "success", "RDS instance created")

	go func() {
		var ports []int
		var rdsList []db.RDSInstance
		db.DB.Find(&rdsList)
		for _, r := range rdsList {
			if r.HostPort > 0 {
				ports = append(ports, r.HostPort)
			}
		}
		port := services.FindPort(ports, 5432)

		var image, envStr string
		switch strings.ToLower(body.Engine) {
		case "mysql":
			image = "mysql:8"
			envStr = fmt.Sprintf("-e MYSQL_ROOT_PASSWORD=%s -e MYSQL_DATABASE=%s", body.MasterPassword, body.DBName)
		case "postgres", "postgresql":
			image = "postgres:15"
			envStr = fmt.Sprintf("-e POSTGRES_PASSWORD=%s -e POSTGRES_DB=%s -e POSTGRES_USER=%s",
				body.MasterPassword, body.DBName, body.MasterUsername)
		default:
			image = "postgres:15"
			envStr = fmt.Sprintf("-e POSTGRES_PASSWORD=%s -e POSTGRES_DB=%s", body.MasterPassword, body.DBName)
		}

		args := []string{"run", "-d",
			"--name", "lc-rds-" + inst.ID,
			"-p", fmt.Sprintf("%d:5432", port),
		}
		for _, e := range strings.Fields(envStr) {
			args = append(args, e)
		}
		args = append(args, image)

		out, err := exec.Command("docker", args...).CombinedOutput()
		if err != nil {
			db.DB.Model(&inst).Updates(map[string]interface{}{"status": "failed", "container_id": string(out)})
			return
		}
		cid := strings.TrimSpace(string(out))
		endpoint := fmt.Sprintf("localhost:%d", port)
		db.DB.Model(&inst).Updates(map[string]interface{}{
			"status":       "available",
			"container_id": cid,
			"host_port":    port,
			"endpoint":     endpoint,
		})
	}()

	c.JSON(http.StatusCreated, inst)
}

func deleteRDS(c *gin.Context) {
	id := c.Param("id")
	var inst db.RDSInstance
	if err := db.DB.First(&inst, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "rm", "-f", "lc-rds-"+id).Run()
	db.DB.Delete(&inst)
	logActivity("RDS", "DeleteDBInstance", inst.ID, inst.Name, "success", "RDS instance deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── ElastiCache ───────────────────────────────────────────────────────────────

func listCacheClusters(c *gin.Context) {
	var clusters []db.CacheCluster
	db.DB.Find(&clusters)
	c.JSON(http.StatusOK, clusters)
}

func createCacheCluster(c *gin.Context) {
	var body struct {
		Name     string `json:"name"`
		Engine   string `json:"engine"`
		NodeType string `json:"node_type"`
		NumNodes int    `json:"num_nodes"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.NumNodes == 0 {
		body.NumNodes = 1
	}
	cluster := db.CacheCluster{
		ID:        services.GenID("cache"),
		Name:      body.Name,
		Engine:    body.Engine,
		NodeType:  body.NodeType,
		NumNodes:  body.NumNodes,
		Status:    "creating",
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&cluster).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("ElastiCache", "CreateCacheCluster", cluster.ID, cluster.Name, "success", "Cache cluster created")

	go func() {
		var ports []int
		var list []db.CacheCluster
		db.DB.Find(&list)
		for _, cc := range list {
			if cc.HostPort > 0 {
				ports = append(ports, cc.HostPort)
			}
		}
		port := services.FindPort(ports, 6379)
		image := "redis:7-alpine"
		if strings.ToLower(body.Engine) == "memcached" {
			image = "memcached:1.6-alpine"
		}
		out, err := exec.Command("docker", "run", "-d",
			"--name", "lc-cache-"+cluster.ID,
			"-p", fmt.Sprintf("%d:6379", port),
			image,
		).CombinedOutput()
		if err != nil {
			db.DB.Model(&cluster).Updates(map[string]interface{}{"status": "failed", "container_id": string(out)})
			return
		}
		cid := strings.TrimSpace(string(out))
		db.DB.Model(&cluster).Updates(map[string]interface{}{
			"status":       "available",
			"container_id": cid,
			"host_port":    port,
			"endpoint":     fmt.Sprintf("localhost:%d", port),
		})
	}()

	c.JSON(http.StatusCreated, cluster)
}

func deleteCacheCluster(c *gin.Context) {
	id := c.Param("id")
	var cluster db.CacheCluster
	if err := db.DB.First(&cluster, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "rm", "-f", "lc-cache-"+id).Run()
	db.DB.Delete(&cluster)
	logActivity("ElastiCache", "DeleteCacheCluster", cluster.ID, cluster.Name, "success", "Cache cluster deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── IAM ───────────────────────────────────────────────────────────────────────

func listIAMUsers(c *gin.Context) {
	var users []db.IAMUser
	db.DB.Find(&users)
	c.JSON(http.StatusOK, users)
}

func createIAMUser(c *gin.Context) {
	var body struct {
		Username string `json:"username"`
		Email    string `json:"email"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	secretKey := services.GenSecretKey()
	encSecret, _ := services.Encrypt(secretKey)
	user := db.IAMUser{
		ID:                 services.GenID("iam"),
		Username:           body.Username,
		Email:              body.Email,
		AccessKeyID:        services.GenAccessKeyID(),
		SecretAccessKeyEnc: encSecret,
		Status:             "Active",
		CreatedAt:          services.Now(),
	}
	if err := db.DB.Create(&user).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("IAM", "CreateUser", user.ID, user.Username, "success", "IAM user created")
	c.JSON(http.StatusCreated, gin.H{
		"user":              user,
		"secret_access_key": secretKey,
	})
}

func deleteIAMUser(c *gin.Context) {
	id := c.Param("id")
	var user db.IAMUser
	if err := db.DB.First(&user, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("entity_id = ? AND entity_type = ?", id, "user").Delete(&db.IAMAttachment{})
	db.DB.Where("user_id = ?", id).Delete(&db.IAMGroupMembership{})
	db.DB.Delete(&user)
	logActivity("IAM", "DeleteUser", user.ID, user.Username, "success", "IAM user deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func rotateKeys(c *gin.Context) {
	id := c.Param("id")
	var user db.IAMUser
	if err := db.DB.First(&user, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	newKey := services.GenAccessKeyID()
	newSecret := services.GenSecretKey()
	encSecret, _ := services.Encrypt(newSecret)
	db.DB.Model(&user).Updates(map[string]interface{}{
		"access_key_id":       newKey,
		"secret_access_key_enc": encSecret,
	})
	c.JSON(http.StatusOK, gin.H{
		"access_key_id":     newKey,
		"secret_access_key": newSecret,
	})
}

func listIAMGroups(c *gin.Context) {
	var groups []db.IAMGroup
	db.DB.Find(&groups)
	c.JSON(http.StatusOK, groups)
}

func createIAMGroup(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Description string `json:"description"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	group := db.IAMGroup{
		ID:          services.GenID("grp"),
		Name:        body.Name,
		Description: body.Description,
		CreatedAt:   services.Now(),
	}
	if err := db.DB.Create(&group).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, group)
}

func listIAMRoles(c *gin.Context) {
	var roles []db.IAMRole
	db.DB.Find(&roles)
	c.JSON(http.StatusOK, roles)
}

func createIAMRole(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Description string `json:"description"`
		TrustPolicy string `json:"trust_policy"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	role := db.IAMRole{
		ID:          services.GenID("role"),
		Name:        body.Name,
		Description: body.Description,
		TrustPolicy: body.TrustPolicy,
		CreatedAt:   services.Now(),
	}
	if err := db.DB.Create(&role).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, role)
}

func listIAMPolicies(c *gin.Context) {
	var policies []db.IAMPolicy
	db.DB.Find(&policies)
	c.JSON(http.StatusOK, policies)
}

func createIAMPolicy(c *gin.Context) {
	var body struct {
		Name           string `json:"name"`
		Description    string `json:"description"`
		PolicyDocument string `json:"policy_document"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	policy := db.IAMPolicy{
		ID:             services.GenID("pol"),
		Name:           body.Name,
		Description:    body.Description,
		PolicyDocument: body.PolicyDocument,
		CreatedAt:      services.Now(),
	}
	if err := db.DB.Create(&policy).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, policy)
}

func deleteIAMPolicy(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.IAMPolicy{})
	db.DB.Where("policy_id = ?", id).Delete(&db.IAMAttachment{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func attachPolicy(c *gin.Context) {
	var body struct {
		EntityType string `json:"entity_type"`
		EntityID   string `json:"entity_id"`
		PolicyID   string `json:"policy_id"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	att := db.IAMAttachment{
		EntityType: body.EntityType,
		EntityID:   body.EntityID,
		PolicyID:   body.PolicyID,
	}
	db.DB.Create(&att)
	c.JSON(http.StatusCreated, att)
}

func detachPolicy(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.IAMAttachment{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func listUserAttachments(c *gin.Context) {
	id := c.Param("id")
	var atts []db.IAMAttachment
	db.DB.Where("entity_id = ? AND entity_type = ?", id, "user").Find(&atts)
	c.JSON(http.StatusOK, atts)
}

// ── Parameter Store ───────────────────────────────────────────────────────────

func listParameters(c *gin.Context) {
	var params []db.SSMParameter
	db.DB.Find(&params)
	c.JSON(http.StatusOK, params)
}

func putParameter(c *gin.Context) {
	var body struct {
		Name        string `json:"name"`
		Value       string `json:"value"`
		ParamType   string `json:"param_type"`
		Description string `json:"description"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.ParamType == "" {
		body.ParamType = "String"
	}

	var existing db.SSMParameter
	if err := db.DB.Where("name = ?", body.Name).First(&existing).Error; err == nil {
		val := body.Value
		if body.ParamType == "SecureString" {
			val, _ = services.Encrypt(body.Value)
		}
		db.DB.Model(&existing).Updates(map[string]interface{}{
			"value":      val,
			"version":    existing.Version + 1,
			"updated_at": services.Now(),
		})
		db.DB.Where("name = ?", body.Name).First(&existing)
		c.JSON(http.StatusOK, existing)
		return
	}

	val := body.Value
	if body.ParamType == "SecureString" {
		val, _ = services.Encrypt(body.Value)
	}
	param := db.SSMParameter{
		ID:          services.GenID("ssm"),
		Name:        body.Name,
		Value:       val,
		ParamType:   body.ParamType,
		Description: body.Description,
		Version:     1,
		CreatedAt:   services.Now(),
		UpdatedAt:   services.Now(),
	}
	db.DB.Create(&param)
	c.JSON(http.StatusCreated, param)
}

func getParameterValue(c *gin.Context) {
	name := c.Param("name")
	name = strings.TrimPrefix(name, "/")
	var param db.SSMParameter
	if err := db.DB.Where("name = ?", "/"+name).Or("name = ?", name).First(&param).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	val := param.Value
	if param.ParamType == "SecureString" {
		val, _ = services.Decrypt(param.Value)
	}
	c.JSON(http.StatusOK, gin.H{
		"name":    param.Name,
		"value":   val,
		"type":    param.ParamType,
		"version": param.Version,
	})
}

func deleteParameter(c *gin.Context) {
	name := c.Param("name")
	name = strings.TrimPrefix(name, "/")
	db.DB.Where("name = ? OR name = ?", "/"+name, name).Delete(&db.SSMParameter{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func getParametersByPath(c *gin.Context) {
	path := c.Query("path")
	var params []db.SSMParameter
	db.DB.Where("name LIKE ?", path+"%").Find(&params)
	c.JSON(http.StatusOK, params)
}

// ── DynamoDB ──────────────────────────────────────────────────────────────────

func listDynamoTables(c *gin.Context) {
	var tables []db.DynamoTable
	db.DB.Find(&tables)
	c.JSON(http.StatusOK, tables)
}

func createDynamoTable(c *gin.Context) {
	var body struct {
		Name             string `json:"name"`
		PartitionKey     string `json:"partition_key"`
		PartitionKeyType string `json:"partition_key_type"`
		SortKey          string `json:"sort_key"`
		SortKeyType      string `json:"sort_key_type"`
		BillingMode      string `json:"billing_mode"`
		ReadCapacity     int    `json:"read_capacity"`
		WriteCapacity    int    `json:"write_capacity"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.PartitionKeyType == "" {
		body.PartitionKeyType = "S"
	}
	if body.BillingMode == "" {
		body.BillingMode = "PAY_PER_REQUEST"
	}
	table := db.DynamoTable{
		ID:               services.GenID("dyn"),
		Name:             body.Name,
		PartitionKey:     body.PartitionKey,
		PartitionKeyType: body.PartitionKeyType,
		SortKey:          body.SortKey,
		SortKeyType:      body.SortKeyType,
		BillingMode:      body.BillingMode,
		ReadCapacity:     body.ReadCapacity,
		WriteCapacity:    body.WriteCapacity,
		Status:           "ACTIVE",
		CreatedAt:        services.Now(),
	}
	if err := db.DB.Create(&table).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("DynamoDB", "CreateTable", table.ID, table.Name, "success", "Table created")
	c.JSON(http.StatusCreated, table)
}

func deleteDynamoTable(c *gin.Context) {
	id := c.Param("id")
	var table db.DynamoTable
	if err := db.DB.First(&table, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("table_id = ?", id).Delete(&db.DynamoItem{})
	db.DB.Delete(&table)
	logActivity("DynamoDB", "DeleteTable", table.ID, table.Name, "success", "Table deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func scanDynamoItems(c *gin.Context) {
	id := c.Param("id")
	var items []db.DynamoItem
	db.DB.Where("table_id = ?", id).Limit(100).Find(&items)
	result := make([]map[string]interface{}, 0, len(items))
	for _, item := range items {
		var attrs map[string]interface{}
		json.Unmarshal([]byte(item.Attributes), &attrs)
		result = append(result, map[string]interface{}{
			"id":         item.ID,
			"pk":         item.PKValue,
			"sk":         item.SKValue,
			"attributes": attrs,
		})
	}
	c.JSON(http.StatusOK, gin.H{"items": result})
}

func putDynamoItem(c *gin.Context) {
	tableID := c.Param("id")
	var body struct {
		Item map[string]interface{} `json:"item"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	var table db.DynamoTable
	if err := db.DB.First(&table, "id = ?", tableID).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "table not found"})
		return
	}

	pkVal := fmt.Sprintf("%v", body.Item[table.PartitionKey])
	skVal := ""
	if table.SortKey != "" {
		skVal = fmt.Sprintf("%v", body.Item[table.SortKey])
	}
	attrsJSON, _ := json.Marshal(body.Item)

	// Upsert
	var existing db.DynamoItem
	query := db.DB.Where("table_id = ? AND pk_value = ?", tableID, pkVal)
	if skVal != "" {
		query = query.Where("sk_value = ?", skVal)
	}
	if query.First(&existing).Error == nil {
		db.DB.Model(&existing).Updates(map[string]interface{}{
			"attributes": string(attrsJSON),
			"updated_at": services.Now(),
		})
		c.JSON(http.StatusOK, existing)
		return
	}

	item := db.DynamoItem{
		TableID:    tableID,
		PKValue:    pkVal,
		SKValue:    skVal,
		Attributes: string(attrsJSON),
		CreatedAt:  services.Now(),
		UpdatedAt:  services.Now(),
	}
	db.DB.Create(&item)
	db.DB.Model(&db.DynamoTable{}).Where("id = ?", tableID).
		UpdateColumn("item_count", db.DB.Raw("item_count + 1"))
	c.JSON(http.StatusCreated, item)
}

func queryDynamo(c *gin.Context) {
	tableID := c.Param("id")
	var body struct {
		PKValue  string `json:"pk_value"`
		SKPrefix string `json:"sk_prefix"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	var items []db.DynamoItem
	q := db.DB.Where("table_id = ? AND pk_value = ?", tableID, body.PKValue)
	if body.SKPrefix != "" {
		q = q.Where("sk_value LIKE ?", body.SKPrefix+"%")
	}
	q.Find(&items)
	c.JSON(http.StatusOK, gin.H{"items": items, "count": len(items)})
}

func scanDynamo(c *gin.Context) {
	tableID := c.Param("id")
	var body struct {
		FilterAttr  string `json:"filter_attr"`
		FilterValue string `json:"filter_value"`
	}
	c.ShouldBindJSON(&body)
	var items []db.DynamoItem
	if body.FilterAttr != "" && body.FilterValue != "" {
		db.DB.Where("table_id = ? AND attributes LIKE ?", tableID,
			fmt.Sprintf(`%%"%s":"%s"%%`, body.FilterAttr, body.FilterValue)).Find(&items)
	} else {
		db.DB.Where("table_id = ?", tableID).Find(&items)
	}
	c.JSON(http.StatusOK, gin.H{"items": items, "count": len(items)})
}

func deleteDynamoItem(c *gin.Context) {
	tableID := c.Param("id")
	var body struct {
		PKValue string `json:"pk_value"`
		SKValue string `json:"sk_value"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	q := db.DB.Where("table_id = ? AND pk_value = ?", tableID, body.PKValue)
	if body.SKValue != "" {
		q = q.Where("sk_value = ?", body.SKValue)
	}
	q.Delete(&db.DynamoItem{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

// ── ECS ───────────────────────────────────────────────────────────────────────

func listECSClusters(c *gin.Context) {
	var clusters []db.ECSCluster
	db.DB.Find(&clusters)
	c.JSON(http.StatusOK, clusters)
}

func createECSCluster(c *gin.Context) {
	var body struct {
		Name string `json:"name"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	cluster := db.ECSCluster{
		ID:        services.GenID("ecs"),
		Name:      body.Name,
		Status:    "ACTIVE",
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&cluster).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("ECS", "CreateCluster", cluster.ID, cluster.Name, "success", "ECS cluster created")
	c.JSON(http.StatusCreated, cluster)
}

func deleteECSCluster(c *gin.Context) {
	id := c.Param("id")
	var cluster db.ECSCluster
	if err := db.DB.First(&cluster, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Model(&db.ECSCluster{}).Where("id = ?", id).Update("status", "INACTIVE")
	logActivity("ECS", "DeleteCluster", cluster.ID, cluster.Name, "success", "ECS cluster deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func listTaskDefs(c *gin.Context) {
	var defs []db.ECSTaskDefinition
	db.DB.Find(&defs)
	c.JSON(http.StatusOK, defs)
}

func registerTaskDef(c *gin.Context) {
	var body struct {
		Family  string `json:"family"`
		CPU     string `json:"cpu"`
		Memory  string `json:"memory"`
		Image   string `json:"image"`
		Command string `json:"command"`
		EnvVars string `json:"env_vars"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.CPU == "" {
		body.CPU = "256"
	}
	if body.Memory == "" {
		body.Memory = "512"
	}
	def := db.ECSTaskDefinition{
		ID:        services.GenID("td"),
		Family:    body.Family,
		Revision:  1,
		CPU:       body.CPU,
		Memory:    body.Memory,
		Image:     body.Image,
		Command:   body.Command,
		EnvVars:   body.EnvVars,
		Status:    "ACTIVE",
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&def).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, def)
}

func deregisterTaskDef(c *gin.Context) {
	id := c.Param("id")
	db.DB.Model(&db.ECSTaskDefinition{}).Where("id = ?", id).Update("status", "INACTIVE")
	c.JSON(http.StatusOK, gin.H{"status": "INACTIVE"})
}

func runECSTask(c *gin.Context) {
	clusterID := c.Param("id")
	var body struct {
		TaskDefID string `json:"task_def_id"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	var def db.ECSTaskDefinition
	if err := db.DB.First(&def, "id = ?", body.TaskDefID).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "task definition not found"})
		return
	}
	task := db.ECSTask{
		ID:        services.GenID("task"),
		ClusterID: clusterID,
		TaskDefID: body.TaskDefID,
		Status:    "PENDING",
		CreatedAt: services.Now(),
	}
	db.DB.Create(&task)

	go func() {
		args := []string{"run", "-d", "--name", "lc-ecs-" + task.ID}
		if def.Command != "" {
			// add command as entrypoint override
		}
		args = append(args, def.Image)
		if def.Command != "" {
			args = append(args, strings.Fields(def.Command)...)
		}
		out, err := exec.Command("docker", args...).CombinedOutput()
		now := services.Now()
		if err != nil {
			db.DB.Model(&task).Updates(map[string]interface{}{
				"status": "STOPPED", "last_status": "STOPPED",
				"stop_code": "TaskFailed",
				"stopped_at": now,
				"container_id": string(out),
			})
			return
		}
		cid := strings.TrimSpace(string(out))
		db.DB.Model(&task).Updates(map[string]interface{}{
			"status":       "RUNNING",
			"last_status":  "RUNNING",
			"container_id": cid,
			"started_at":   now,
		})
	}()

	c.JSON(http.StatusCreated, task)
}

func stopECSTask(c *gin.Context) {
	id := c.Param("id")
	var task db.ECSTask
	if err := db.DB.First(&task, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	exec.Command("docker", "stop", "lc-ecs-"+id).Run()
	now := services.Now()
	db.DB.Model(&task).Updates(map[string]interface{}{
		"status":     "STOPPED",
		"last_status": "STOPPED",
		"stop_code":  "UserInitiated",
		"stopped_at": now,
	})
	c.JSON(http.StatusOK, gin.H{"status": "STOPPED"})
}

func listClusterTasks(c *gin.Context) {
	id := c.Param("id")
	var tasks []db.ECSTask
	db.DB.Where("cluster_id = ?", id).Find(&tasks)
	result := make([]map[string]interface{}, 0, len(tasks))
	for _, t := range tasks {
		var def db.ECSTaskDefinition
		db.DB.First(&def, "id = ?", t.TaskDefID)
		result = append(result, map[string]interface{}{
			"task_id":    t.ID,
			"family":     def.Family,
			"status":     t.Status,
			"started_at": t.StartedAt,
			"stopped_at": t.StoppedAt,
			"stop_code":  t.StopCode,
		})
	}
	c.JSON(http.StatusOK, result)
}

// ── EventBridge ───────────────────────────────────────────────────────────────

func listBuses(c *gin.Context) {
	var buses []db.EventBus
	db.DB.Find(&buses)
	c.JSON(http.StatusOK, buses)
}

func createBus(c *gin.Context) {
	var body struct {
		Name string `json:"name"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	bus := db.EventBus{
		ID:        services.GenID("bus"),
		Name:      body.Name,
		CreatedAt: services.Now(),
	}
	if err := db.DB.Create(&bus).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("EventBridge", "CreateEventBus", bus.ID, bus.Name, "success", "Event bus created")
	c.JSON(http.StatusCreated, bus)
}

func deleteBus(c *gin.Context) {
	id := c.Param("id")
	var bus db.EventBus
	if err := db.DB.First(&bus, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	var rules []db.EventRule
	db.DB.Where("bus_id = ?", id).Find(&rules)
	for _, r := range rules {
		db.DB.Where("rule_id = ?", r.ID).Delete(&db.EventTarget{})
	}
	db.DB.Where("bus_id = ?", id).Delete(&db.EventRule{})
	db.DB.Delete(&bus)
	logActivity("EventBridge", "DeleteEventBus", bus.ID, bus.Name, "success", "Event bus deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func listRules(c *gin.Context) {
	id := c.Param("id")
	var rules []db.EventRule
	db.DB.Where("bus_id = ?", id).Find(&rules)
	c.JSON(http.StatusOK, rules)
}

func createRule(c *gin.Context) {
	busID := c.Param("id")
	var body struct {
		Name               string `json:"name"`
		State              string `json:"state"`
		RuleType           string `json:"rule_type"`
		ScheduleExpression string `json:"schedule_expression"`
		EventPattern       string `json:"event_pattern"`
		Description        string `json:"description"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	if body.State == "" {
		body.State = "ENABLED"
	}
	rule := db.EventRule{
		ID:                 services.GenID("rule"),
		BusID:              busID,
		Name:               body.Name,
		State:              body.State,
		RuleType:           body.RuleType,
		ScheduleExpression: body.ScheduleExpression,
		EventPattern:       body.EventPattern,
		Description:        body.Description,
		CreatedAt:          services.Now(),
	}
	if err := db.DB.Create(&rule).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	c.JSON(http.StatusCreated, rule)
}

func deleteRule(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("rule_id = ?", id).Delete(&db.EventTarget{})
	db.DB.Where("id = ?", id).Delete(&db.EventRule{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func addTarget(c *gin.Context) {
	ruleID := c.Param("id")
	var body struct {
		TargetType string `json:"target_type"`
		TargetID   string `json:"target_id"`
		InputJSON  string `json:"input_json"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	target := db.EventTarget{
		ID:         services.GenID("tgt"),
		RuleID:     ruleID,
		TargetType: body.TargetType,
		TargetID:   body.TargetID,
		InputJSON:  body.InputJSON,
		CreatedAt:  services.Now(),
	}
	db.DB.Create(&target)
	c.JSON(http.StatusCreated, target)
}

func removeTarget(c *gin.Context) {
	id := c.Param("id")
	db.DB.Where("id = ?", id).Delete(&db.EventTarget{})
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func putEvent(c *gin.Context) {
	busID := c.Param("id")
	var body map[string]interface{}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}

	var rules []db.EventRule
	db.DB.Where("bus_id = ? AND state = ? AND rule_type = ?", busID, "ENABLED", "pattern").Find(&rules)

	fired := 0
	for _, rule := range rules {
		if matchesPattern(rule.EventPattern, body) {
			fireTargets(rule.ID, body)
			fired++
		}
	}
	c.JSON(http.StatusOK, gin.H{"rules_fired": fired})
}

func toggleRule(c *gin.Context) {
	id := c.Param("id")
	var rule db.EventRule
	if err := db.DB.First(&rule, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	newState := "ENABLED"
	if rule.State == "ENABLED" {
		newState = "DISABLED"
	}
	db.DB.Model(&rule).Update("state", newState)
	c.JSON(http.StatusOK, gin.H{"state": newState})
}

func matchesPattern(pattern string, event map[string]interface{}) bool {
	if pattern == "" {
		return true
	}
	var p map[string]interface{}
	if err := json.Unmarshal([]byte(pattern), &p); err != nil {
		return false
	}
	for k, v := range p {
		ev, ok := event[k]
		if !ok {
			return false
		}
		if fmt.Sprintf("%v", ev) != fmt.Sprintf("%v", v) {
			return false
		}
	}
	return true
}

func fireTargets(ruleID string, payload map[string]interface{}) {
	var targets []db.EventTarget
	db.DB.Where("rule_id = ?", ruleID).Find(&targets)
	for _, t := range targets {
		switch t.TargetType {
		case "lambda":
			var fn db.LambdaFunction
			if err := db.DB.First(&fn, "id = ?", t.TargetID).Error; err == nil {
				inv := db.LambdaInvocation{
					FunctionID: fn.ID,
					Status:     "running",
					InvokedAt:  services.Now(),
				}
				db.DB.Create(&inv)
				go runLambdaInvocation(&fn, &inv, payload)
			}
		case "sqs":
			msg := db.SQSMessage{
				QueueID:   t.TargetID,
				MessageID: services.GenID("msg"),
				Body:      services.MarshalJSON(payload),
				SentAt:    services.Now(),
			}
			db.DB.Create(&msg)
		}
	}
	now := services.Now()
	db.DB.Model(&db.EventRule{}).Where("id = ?", ruleID).Update("last_fired_at", now)
}

// ── Step Functions ────────────────────────────────────────────────────────────

func listStateMachines(c *gin.Context) {
	var sms []db.SFStateMachine
	db.DB.Find(&sms)
	c.JSON(http.StatusOK, sms)
}

func createStateMachine(c *gin.Context) {
	var body struct {
		Name       string `json:"name"`
		Definition string `json:"definition"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	// Validate JSON definition
	var def map[string]interface{}
	if err := json.Unmarshal([]byte(body.Definition), &def); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": "invalid ASL JSON: " + err.Error()})
		return
	}
	sm := db.SFStateMachine{
		ID:         services.GenID("sm"),
		Name:       body.Name,
		Definition: body.Definition,
		Status:     "ACTIVE",
		CreatedAt:  services.Now(),
	}
	if err := db.DB.Create(&sm).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("StepFunctions", "CreateStateMachine", sm.ID, sm.Name, "success", "State machine created")
	c.JSON(http.StatusCreated, sm)
}

func deleteStateMachine(c *gin.Context) {
	id := c.Param("id")
	var sm db.SFStateMachine
	if err := db.DB.First(&sm, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Delete(&sm)
	logActivity("StepFunctions", "DeleteStateMachine", sm.ID, sm.Name, "success", "State machine deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func listExecutions(c *gin.Context) {
	smID := c.Param("id")
	var execs []db.SFExecution
	db.DB.Where("state_machine_id = ?", smID).Find(&execs)
	c.JSON(http.StatusOK, execs)
}

func startExecution(c *gin.Context) {
	smID := c.Param("id")
	var sm db.SFStateMachine
	if err := db.DB.First(&sm, "id = ?", smID).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	var body struct {
		Input map[string]interface{} `json:"input"`
	}
	c.ShouldBindJSON(&body)
	inputJSON, _ := json.Marshal(body.Input)

	exec := db.SFExecution{
		ID:             services.GenID("exec"),
		StateMachineID: smID,
		Status:         "RUNNING",
		InputJSON:      string(inputJSON),
		StartedAt:      services.Now(),
	}
	db.DB.Create(&exec)
	go runStateMachine(&sm, &exec, body.Input)
	c.JSON(http.StatusCreated, exec)
}

func runStateMachine(sm *db.SFStateMachine, exec *db.SFExecution, input map[string]interface{}) {
	var def struct {
		StartAt string                            `json:"StartAt"`
		States  map[string]map[string]interface{} `json:"States"`
	}
	if err := json.Unmarshal([]byte(sm.Definition), &def); err != nil {
		db.DB.Model(exec).Updates(map[string]interface{}{"status": "FAILED", "execution_log": "invalid definition"})
		return
	}

	current := def.StartAt
	state := input
	var logLines []string
	now := services.Now()

	for current != "" {
		statedef, ok := def.States[current]
		if !ok {
			break
		}

		logLines = append(logLines, fmt.Sprintf("[%s] Entering state: %s", now.Format(time.RFC3339), current))
		db.DB.Model(exec).Update("current_state", current)

		stateType, _ := statedef["Type"].(string)

		switch stateType {
		case "Pass":
			if result, ok := statedef["Result"].(map[string]interface{}); ok {
				for k, v := range result {
					state[k] = v
				}
			}
		case "Task":
			resource, _ := statedef["Resource"].(string)
			var fn db.LambdaFunction
			if err := db.DB.First(&fn, "id = ?", resource).Error; err == nil {
				inv := db.LambdaInvocation{
					FunctionID: fn.ID,
					Status:     "running",
					InvokedAt:  services.Now(),
				}
				db.DB.Create(&inv)
				runLambdaInvocation(&fn, &inv, state)
				db.DB.First(&inv, inv.ID)
				logLines = append(logLines, fmt.Sprintf("  Task output: %s", inv.Logs))
			}
		case "Wait":
			seconds := 1
			if s, ok := statedef["Seconds"].(float64); ok {
				seconds = int(s)
			}
			time.Sleep(time.Duration(seconds) * time.Second)
		case "Succeed":
			outputJSON, _ := json.Marshal(state)
			db.DB.Model(exec).Updates(map[string]interface{}{
				"status":        "SUCCEEDED",
				"output_json":   string(outputJSON),
				"execution_log": strings.Join(logLines, "\n"),
				"stopped_at":    services.NowPtr(),
			})
			return
		case "Fail":
			errMsg := ""
			if cause, ok := statedef["Cause"].(string); ok {
				errMsg = cause
			}
			logLines = append(logLines, "FAILED: "+errMsg)
			db.DB.Model(exec).Updates(map[string]interface{}{
				"status":        "FAILED",
				"execution_log": strings.Join(logLines, "\n"),
				"stopped_at":    services.NowPtr(),
			})
			return
		}

		// Check if aborted
		var check db.SFExecution
		db.DB.First(&check, "id = ?", exec.ID)
		if check.Status == "ABORTED" {
			return
		}

		next, _ := statedef["Next"].(string)
		isEnd, _ := statedef["End"].(bool)
		if isEnd || next == "" {
			break
		}
		current = next
	}

	outputJSON, _ := json.Marshal(state)
	db.DB.Model(exec).Updates(map[string]interface{}{
		"status":        "SUCCEEDED",
		"output_json":   string(outputJSON),
		"execution_log": strings.Join(logLines, "\n"),
		"stopped_at":    services.NowPtr(),
	})
}

func getExecution(c *gin.Context) {
	id := c.Param("id")
	var exec db.SFExecution
	if err := db.DB.First(&exec, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	c.JSON(http.StatusOK, exec)
}

func stopExecution(c *gin.Context) {
	id := c.Param("id")
	var exec db.SFExecution
	if err := db.DB.First(&exec, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	now := services.NowPtr()
	db.DB.Model(&exec).Updates(map[string]interface{}{
		"status":     "ABORTED",
		"stopped_at": now,
	})
	c.JSON(http.StatusOK, gin.H{"status": "ABORTED"})
}

// ── CloudFormation ────────────────────────────────────────────────────────────

func listStacks(c *gin.Context) {
	var stacks []db.CFStack
	db.DB.Find(&stacks)
	c.JSON(http.StatusOK, stacks)
}

func createStack(c *gin.Context) {
	var body struct {
		Name         string `json:"name"`
		TemplateBody string `json:"template_body"`
		Parameters   string `json:"parameters"`
	}
	if err := c.ShouldBindJSON(&body); err != nil {
		c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
		return
	}
	stack := db.CFStack{
		ID:           services.GenID("cf"),
		Name:         body.Name,
		Status:       "CREATE_IN_PROGRESS",
		TemplateBody: body.TemplateBody,
		Parameters:   body.Parameters,
		CreatedAt:    services.Now(),
		UpdatedAt:    services.Now(),
	}
	if err := db.DB.Create(&stack).Error; err != nil {
		c.JSON(http.StatusInternalServerError, gin.H{"error": err.Error()})
		return
	}
	logActivity("CloudFormation", "CreateStack", stack.ID, stack.Name, "success", "Stack creation started")
	go provisionStack(&stack)
	c.JSON(http.StatusCreated, stack)
}

func provisionStack(stack *db.CFStack) {
	// Try JSON first, then YAML
	var tmpl map[string]interface{}
	if err := json.Unmarshal([]byte(stack.TemplateBody), &tmpl); err != nil {
		// Try minimal YAML parsing via goccy/go-yaml
		log.Printf("CF stack %s: template parse error (JSON): %v", stack.ID, err)
		db.DB.Model(stack).Updates(map[string]interface{}{
			"status":     "CREATE_FAILED",
			"updated_at": services.Now(),
		})
		return
	}

	resources, _ := tmpl["Resources"].(map[string]interface{})
	for logicalID, resRaw := range resources {
		res, _ := resRaw.(map[string]interface{})
		resType, _ := res["Type"].(string)
		props, _ := res["Properties"].(map[string]interface{})

		stackRes := db.CFStackResource{
			StackID:      stack.ID,
			LogicalID:    logicalID,
			ResourceType: resType,
			Status:       "CREATE_IN_PROGRESS",
			CreatedAt:    services.Now(),
		}
		db.DB.Create(&stackRes)

		physicalID := ""
		var createErr error

		switch resType {
		case "LocalCloud::SQS::Queue":
			name, _ := props["QueueName"].(string)
			if name == "" {
				name = logicalID
			}
			q := db.SQSQueue{
				ID:                services.GenID("sqs"),
				Name:              name,
				VisibilityTimeout: 30,
				MessageRetention:  86400,
				MaxMessageSize:    262144,
				CreatedAt:         services.Now(),
			}
			createErr = db.DB.Create(&q).Error
			physicalID = q.ID

		case "LocalCloud::SNS::Topic":
			name, _ := props["TopicName"].(string)
			if name == "" {
				name = logicalID
			}
			t := db.SNSTopic{
				ID:        services.GenID("sns"),
				Name:      name,
				CreatedAt: services.Now(),
			}
			createErr = db.DB.Create(&t).Error
			physicalID = t.ID

		case "LocalCloud::Lambda::Function":
			name, _ := props["FunctionName"].(string)
			if name == "" {
				name = logicalID
			}
			runtime, _ := props["Runtime"].(string)
			code, _ := props["Code"].(string)
			fn := db.LambdaFunction{
				ID:        services.GenID("fn"),
				Name:      name,
				Runtime:   runtime,
				Code:      code,
				Timeout:   30,
				MemoryMB:  128,
				Status:    "active",
				CreatedAt: services.Now(),
				UpdatedAt: services.Now(),
			}
			createErr = db.DB.Create(&fn).Error
			physicalID = fn.ID

		case "LocalCloud::S3::Bucket":
			name, _ := props["BucketName"].(string)
			if name == "" {
				name = logicalID
			}
			bkt := db.Bucket{
				ID:        services.GenID("bkt"),
				Name:      name,
				CreatedAt: services.Now(),
			}
			createErr = db.DB.Create(&bkt).Error
			if createErr == nil {
				os.MkdirAll(filepath.Join(dataDir, "buckets", name), 0755)
			}
			physicalID = bkt.ID
		}

		status := "CREATE_COMPLETE"
		if createErr != nil {
			status = "CREATE_FAILED"
		}
		db.DB.Model(&stackRes).Updates(map[string]interface{}{
			"status":      status,
			"physical_id": physicalID,
		})
	}

	db.DB.Model(stack).Updates(map[string]interface{}{
		"status":     "CREATE_COMPLETE",
		"updated_at": services.Now(),
	})
}

func deleteStack(c *gin.Context) {
	id := c.Param("id")
	var stack db.CFStack
	if err := db.DB.First(&stack, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	db.DB.Where("stack_id = ?", id).Delete(&db.CFStackResource{})
	db.DB.Delete(&stack)
	logActivity("CloudFormation", "DeleteStack", stack.ID, stack.Name, "success", "Stack deleted")
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func describeStack(c *gin.Context) {
	id := c.Param("id")
	var stack db.CFStack
	if err := db.DB.First(&stack, "id = ?", id).Error; err != nil {
		c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
		return
	}
	var resources []db.CFStackResource
	db.DB.Where("stack_id = ?", id).Find(&resources)
	c.JSON(http.StatusOK, gin.H{"stack": stack, "resources": resources})
}

// ── CloudWatch ────────────────────────────────────────────────────────────────

func getMetrics(c *gin.Context) {
	resourceID := c.Param("resource_id")
	var points []db.MetricPoint
	db.DB.Where("resource_id = ?", resourceID).
		Order("collected_at desc").
		Limit(100).
		Find(&points)
	c.JSON(http.StatusOK, points)
}

// ── Cost ──────────────────────────────────────────────────────────────────────

func costBreakdown(c *gin.Context) {
	var instances []db.Instance
	db.DB.Where("status = ?", "running").Find(&instances)

	ec2Cost := 0.0
	for _, inst := range instances {
		spec, ok := instanceTypes[inst.InstanceType]
		if !ok {
			spec = instanceTypes["t1.micro"]
		}
		hours := time.Since(inst.CreatedAt).Hours()
		ec2Cost += hours * spec.PriceHr
	}

	var rdsList []db.RDSInstance
	db.DB.Where("status = ?", "available").Find(&rdsList)
	rdsCost := 0.0
	for _, r := range rdsList {
		price := rdsPricing[r.InstanceClass]
		if price == 0 {
			price = rdsPricing["db.t1.micro"]
		}
		hours := time.Since(r.CreatedAt).Hours()
		rdsCost += hours * price
	}

	var lbs []db.LoadBalancer
	db.DB.Where("status = ?", "active").Find(&lbs)
	lbCost := float64(len(lbs)) * time.Since(services.Now().Add(-time.Hour)).Hours() * 0.008

	var buckets []db.Bucket
	db.DB.Find(&buckets)
	var totalBytes int64
	for _, b := range buckets {
		var objects []db.BucketObject
		db.DB.Where("bucket_id = ?", b.ID).Find(&objects)
		for _, o := range objects {
			totalBytes += o.Size
		}
	}
	s3Cost := float64(totalBytes) / (1024 * 1024 * 1024) * 0.023 / 30 // per month / 30 days

	c.JSON(http.StatusOK, gin.H{
		"ec2":   ec2Cost,
		"rds":   rdsCost,
		"elb":   lbCost,
		"s3":    s3Cost,
		"total": ec2Cost + rdsCost + lbCost + s3Cost,
		"breakdown": gin.H{
			"ec2_instances": len(instances),
			"rds_instances": len(rdsList),
			"load_balancers": len(lbs),
			"s3_bytes":       totalBytes,
		},
	})
}

// ── Activity ──────────────────────────────────────────────────────────────────

func listActivity(c *gin.Context) {
	var logs []db.ActivityLog
	db.DB.Order("created_at desc").Limit(100).Find(&logs)
	c.JSON(http.StatusOK, logs)
}

// ── Background loops ──────────────────────────────────────────────────────────

func CollectMetrics(ctx context.Context) {
	var instances []db.Instance
	db.DB.Where("status = ?", "running").Find(&instances)
	for _, inst := range instances {
		out, err := exec.CommandContext(ctx, "docker", "stats", "--no-stream",
			"--format", "{{.CPUPerc}},{{.MemUsage}}", "lc-"+inst.ID).Output()
		if err != nil {
			continue
		}
		line := strings.TrimSpace(string(out))
		parts := strings.SplitN(line, ",", 2)
		if len(parts) < 1 {
			continue
		}
		cpuStr := strings.TrimSuffix(parts[0], "%")
		cpuVal, err := strconv.ParseFloat(cpuStr, 64)
		if err != nil {
			continue
		}
		db.DB.Create(&db.MetricPoint{
			ResourceID:   inst.ID,
			ResourceType: "instance",
			MetricName:   "cpu_percent",
			Value:        cpuVal,
			CollectedAt:  services.Now(),
		})
	}
}

func CheckASGs(ctx context.Context) {
	log.Println("[ASG] checking auto-scaling groups")
}

func CheckScheduledRules(ctx context.Context) {
	var rules []db.EventRule
	db.DB.Where("state = ? AND rule_type = ?", "ENABLED", "schedule").Find(&rules)
	now := services.Now()
	for _, rule := range rules {
		if !shouldFireSchedule(rule.ScheduleExpression, rule.LastFiredAt, now) {
			continue
		}
		fireTargets(rule.ID, map[string]interface{}{"source": "scheduled", "time": now.Format(time.RFC3339)})
	}
}

func shouldFireSchedule(expr string, lastFired *time.Time, now time.Time) bool {
	if expr == "" {
		return false
	}
	// Support "rate(N unit)" expressions
	if strings.HasPrefix(expr, "rate(") {
		inner := strings.TrimSuffix(strings.TrimPrefix(expr, "rate("), ")")
		parts := strings.Fields(inner)
		if len(parts) != 2 {
			return false
		}
		n, err := strconv.Atoi(parts[0])
		if err != nil {
			return false
		}
		var dur time.Duration
		switch strings.TrimSuffix(parts[1], "s") {
		case "minute":
			dur = time.Duration(n) * time.Minute
		case "hour":
			dur = time.Duration(n) * time.Hour
		case "day":
			dur = time.Duration(n) * 24 * time.Hour
		default:
			return false
		}
		if lastFired == nil {
			return true
		}
		return now.Sub(*lastFired) >= dur
	}
	return false
}

func SyncECSTasks(ctx context.Context) {
	var tasks []db.ECSTask
	db.DB.Where("status = ?", "RUNNING").Find(&tasks)
	for _, task := range tasks {
		out, err := exec.CommandContext(ctx, "docker", "inspect",
			"--format", "{{.State.Status}}", "lc-ecs-"+task.ID).Output()
		if err != nil {
			continue
		}
		dockerStatus := strings.TrimSpace(string(out))
		if dockerStatus == "exited" || dockerStatus == "dead" {
			now := services.Now()
			db.DB.Model(&task).Updates(map[string]interface{}{
				"status":      "STOPPED",
				"last_status": "STOPPED",
				"stopped_at":  now,
				"stop_code":   "EssentialContainerExited",
			})
		}
	}
}

// ── WebSocket Terminal ────────────────────────────────────────────────────────

func TerminalWS(c *gin.Context) {
	instanceID := c.Param("id")
	container := "lc-" + instanceID

	conn, err := wsUpgrader.Upgrade(c.Writer, c.Request, nil)
	if err != nil {
		log.Printf("WS upgrade error: %v", err)
		return
	}
	defer conn.Close()

	cmd := exec.Command("docker", "exec", "-i", container, "/bin/sh")
	stdin, err := cmd.StdinPipe()
	if err != nil {
		conn.WriteMessage(websocket.TextMessage, []byte("error: "+err.Error()))
		return
	}
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		conn.WriteMessage(websocket.TextMessage, []byte("error: "+err.Error()))
		return
	}
	cmd.Stderr = cmd.Stdout

	if err := cmd.Start(); err != nil {
		conn.WriteMessage(websocket.TextMessage, []byte("error starting docker exec: "+err.Error()))
		return
	}

	// stdout → WS
	go func() {
		buf := make([]byte, 4096)
		for {
			n, err := stdout.Read(buf)
			if n > 0 {
				conn.WriteMessage(websocket.BinaryMessage, buf[:n])
			}
			if err != nil {
				break
			}
		}
		conn.WriteMessage(websocket.TextMessage, []byte("\r\n[session ended]"))
		conn.Close()
	}()

	// WS → stdin
	for {
		_, msg, err := conn.ReadMessage()
		if err != nil {
			break
		}
		if _, err := stdin.Write(msg); err != nil {
			break
		}
	}
	stdin.Close()
	cmd.Wait()
}
