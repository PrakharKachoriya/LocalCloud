import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from '@/components/Layout'
import Dashboard from '@/pages/Dashboard'
import Compute from '@/pages/Compute'
import Storage from '@/pages/Storage'
import Networking from '@/pages/Networking'
import LoadBalancer from '@/pages/LoadBalancer'
import DNS from '@/pages/DNS'
import Lambda from '@/pages/Lambda'
import SQS from '@/pages/SQS'
import SNS from '@/pages/SNS'
import APIGateway from '@/pages/APIGateway'
import RDS from '@/pages/RDS'
import ElastiCache from '@/pages/ElastiCache'
import IAM from '@/pages/IAM'
import Secrets from '@/pages/Secrets'
import ParameterStore from '@/pages/ParameterStore'
import DynamoDB from '@/pages/DynamoDB'
import ECS from '@/pages/ECS'
import EventBridge from '@/pages/EventBridge'
import StepFunctions from '@/pages/StepFunctions'
import CloudFormation from '@/pages/CloudFormation'
import CloudWatch from '@/pages/CloudWatch'
import Cost from '@/pages/Cost'
import AutoScaling from '@/pages/AutoScaling'
import Activity from '@/pages/Activity'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="compute" element={<Compute />} />
          <Route path="storage" element={<Storage />} />
          <Route path="networking" element={<Networking />} />
          <Route path="loadbalancer" element={<LoadBalancer />} />
          <Route path="dns" element={<DNS />} />
          <Route path="lambda" element={<Lambda />} />
          <Route path="sqs" element={<SQS />} />
          <Route path="sns" element={<SNS />} />
          <Route path="apigateway" element={<APIGateway />} />
          <Route path="rds" element={<RDS />} />
          <Route path="elasticache" element={<ElastiCache />} />
          <Route path="iam" element={<IAM />} />
          <Route path="secrets" element={<Secrets />} />
          <Route path="paramstore" element={<ParameterStore />} />
          <Route path="dynamodb" element={<DynamoDB />} />
          <Route path="ecs" element={<ECS />} />
          <Route path="eventbridge" element={<EventBridge />} />
          <Route path="stepfunctions" element={<StepFunctions />} />
          <Route path="cloudformation" element={<CloudFormation />} />
          <Route path="cloudwatch" element={<CloudWatch />} />
          <Route path="cost" element={<Cost />} />
          <Route path="autoscaling" element={<AutoScaling />} />
          <Route path="activity" element={<Activity />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
