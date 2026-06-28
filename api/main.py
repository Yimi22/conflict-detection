"""
FastAPI后端：提供REST API服务

将业务逻辑暴露为HTTP API，支持前后端分离架构。
"""
import os
import sys
import io
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import logging

# Windows系统设置UTF-8编码
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except Exception:
        pass

from utils.config import load_config
from utils.logger import setup_logger
from agents.intent_translation_agent import IntentTranslationAgent
from agents.conflict_repair_agent import ConflictRepairAgent

# 初始化FastAPI应用
app = FastAPI(
    title="网络策略冲突检测与自修复系统API",
    description="基于Agent的网络策略冲突检测与自动修复系统",
    version="1.0.0"
)

# 配置CORS（允许前端跨域访问）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 从项目根目录加载 .env
_project_root = Path(__file__).resolve().parent.parent
_env_file = _project_root / ".env"
config = load_config(str(_env_file))

# 直接从 .env 文件读取 RYU_CONTROLLER_URL，绕过 load_config（解决 Windows 下始终读成 localhost 的问题）
def _read_ryu_url_from_env() -> str:
    if not _env_file.exists():
        return ""
    try:
        text = _env_file.read_text(encoding="utf-8-sig")
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("RYU_CONTROLLER_URL="):
                val = s.split("=", 1)[1].strip().strip("'\"").strip()
                return val if val else ""
    except Exception:
        pass
    return ""

_ryu_from_file = _read_ryu_url_from_env()
if _ryu_from_file:
    if "simulation" not in config:
        config["simulation"] = {}
    config["simulation"]["ryu_controller_url"] = _ryu_from_file

logger = setup_logger(level=logging.INFO)
_ryu_url = config.get("simulation", {}).get("ryu_controller_url", "")
logger.info(f".env 路径: {_env_file}, 存在: {_env_file.exists()}, RYU_CONTROLLER_URL={_ryu_url or '(未设置，将用默认 localhost:8080)'}")

# 延迟导入工作流（避免循环依赖）
_workflow = None

def get_workflow():
    """获取工作流实例（单例模式）"""
    global _workflow
    if _workflow is None:
        # 导入时使用sys.path确保能找到main模块
        import sys
        from pathlib import Path
        project_root = Path(__file__).parent.parent
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))
        from main import PolicyWorkflow
        _workflow = PolicyWorkflow(config=config)
    return _workflow


# ==================== 请求/响应模型 ====================

class IntentRequest(BaseModel):
    """意图翻译请求"""
    intent: str
    max_repair_iterations: Optional[int] = 3
    model_name: Optional[str] = None  # 可选：指定使用的模型名称
    deploy_to_simulation: Optional[bool] = False  # 可选：是否部署到仿真网络


class PolicyResponse(BaseModel):
    """策略响应模型"""
    intent_id: Optional[str] = None
    policy_id: Optional[str]
    match: Dict[str, Any]
    action: str
    scope: List[str]
    priority: int
    resource_constraints: Dict[str, Any] = {}
    time_window: Optional[Dict[str, Any]] = None
    description: Optional[str] = None


class ConflictResponse(BaseModel):
    """冲突响应模型"""
    conflict_type: str
    policy_ids: List[str]
    severity: str
    description: str
    details: Dict[str, Any] = {}


class WorkflowResponse(BaseModel):
    """工作流响应"""
    policies: List[PolicyResponse]
    conflicts: List[ConflictResponse]
    success: bool
    message: str
    deployment: Optional[Dict[str, Any]] = None  # 可选：策略部署结果
    intent_id: Optional[str] = None  # 本请求对应的意图实例 ID（策略层检测后据此做意图层部署决策）


class DetectionRequest(BaseModel):
    """冲突检测请求"""
    policies: List[Dict[str, Any]]


class RepairRequest(BaseModel):
    """冲突修复请求"""
    policies: List[Dict[str, Any]]
    conflicts: List[Dict[str, Any]]


class VerificationRequest(BaseModel):
    """验证请求"""
    policies: List[Dict[str, Any]]


# ==================== API路由 ====================

@app.get("/")
async def root():
    """根路径"""
    return {
        "name": "网络策略冲突检测与自修复系统API",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "service": "policy-conflict-detection-api"}


@app.post("/api/translate", response_model=WorkflowResponse)
async def translate_intent(request: IntentRequest):
    """
    意图翻译API
    
    将自然语言意图转换为Policy IR
    """
    try:
        workflow = get_workflow()
        logger.info(f"收到意图翻译请求: {request.intent[:50]}...")
        
        # 执行翻译
        policies = workflow.translation_agent.execute(request.intent)
        
        if not policies:
            return WorkflowResponse(
                policies=[],
                conflicts=[],
                success=False,
                message="未能从意图中提取策略",
                intent_id=None,
            )
        
        from utils.policy_identity import bind_intent_to_policies
        intent_id, policies = bind_intent_to_policies(policies)
        policy_responses = [_policy_to_dict(p) for p in policies]
        
        return WorkflowResponse(
            policies=policy_responses,
            conflicts=[],
            success=True,
            message=f"成功生成 {len(policies)} 个策略",
            intent_id=intent_id,
        )
    except Exception as e:
        logger.error(f"意图翻译失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/detect", response_model=Dict[str, Any])
async def detect_conflicts(request: DetectionRequest):
    """
    冲突检测API
    
    检测策略列表中的所有冲突
    """
    try:
        workflow = get_workflow()
        logger.info(f"收到冲突检测请求: {len(request.policies)} 个策略")
        
        # 转换字典为Policy对象
        from core.policy.models import Policy
        policies = [Policy(**p) for p in request.policies]
        
        # 执行冲突检测
        conflicts = workflow.detection_agent.execute(policies)
        
        # 转换为响应模型
        conflict_responses = [_conflict_to_dict(c) for c in conflicts]
        
        return {
            "conflicts": conflict_responses,
            "count": len(conflicts),
            "success": True
        }
    except Exception as e:
        logger.error(f"冲突检测失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/run", response_model=WorkflowResponse)
async def run_workflow(request: IntentRequest):
    """
    完整工作流API
    
    执行完整的策略处理流程：翻译 -> 检测 -> 修复 -> 验证
    
    如果提供了model_name，将优先使用该模型（通过硅基流动）。
    """
    try:
        workflow = get_workflow()
        logger.info(f"收到完整工作流请求: {request.intent[:50]}...")
        
        # 如果提供了model_name，临时更新代理配置
        original_model_name = None
        if request.model_name:
            original_model_name = workflow.config.get("agents", {}).get("model_name")
            if "agents" not in workflow.config:
                workflow.config["agents"] = {}
            workflow.config["agents"]["model_name"] = request.model_name
            # 重新初始化代理以使用新模型
            agent_config = workflow.config.get("agents", {})
            workflow.translation_agent = IntentTranslationAgent(config=agent_config)
            workflow.repair_agent = ConflictRepairAgent(
                knowledge_base=workflow.knowledge_base,
                config=agent_config
            )
            logger.info(f"使用指定模型: {request.model_name}")
        
        # 执行完整工作流
        final_policies, remaining_conflicts, intent_id = workflow.run(
            request.intent,
            max_repair_iterations=request.max_repair_iterations or 3
        )
        
        # 以意图为单位：仅当该意图对应的策略集无冲突时，才整批下发；有冲突则不下发
        deployment_result = None
        if request.deploy_to_simulation and final_policies and len(remaining_conflicts) > 0:
            deployment_result = {
                "success": False,
                "skipped": True,
                "error": "存在未解决冲突，该意图的策略集未下发",
                "deployed_flows": 0,
                "total_flows": 0,
            }
        elif request.deploy_to_simulation and final_policies:
            try:
                from simulation.ryu_interface import RealRyuInterface
                from utils.policy_converter import policies_to_ryu_config
                # 部署时再次从项目根 .env 加载，确保读到 RYU_CONTROLLER_URL（解决 Windows 下连虚拟机 Ryu 的问题）
                load_dotenv(dotenv_path=_env_file)
                ryu_url = (os.getenv("RYU_CONTROLLER_URL") or
                           config.get("simulation", {}).get("ryu_controller_url") or
                           "http://localhost:8080")
                logger.info(f"部署到仿真: 使用 Ryu 地址 {ryu_url}")
                ryu = RealRyuInterface(controller_url=ryu_url)
                
                if ryu.connect():
                    flow_entries = policies_to_ryu_config(final_policies)
                    # 获取当前连接的交换机列表，只向存在的交换机下发表
                    try:
                        import requests
                        r = requests.get(f"{ryu_url}/stats/switches", timeout=5)
                        connected_dpids = set(r.json()) if r.status_code == 200 else {1}
                    except Exception:
                        connected_dpids = {1}  # 默认 Mininet 只有 dpid=1
                    # Mininet 默认拓扑主机名 -> IP 映射
                    host_to_ip = {"h1": "10.0.0.1", "h2": "10.0.0.2", "h3": "10.0.0.3", "h4": "10.0.0.4"}
                    deployed_count = 0
                    for flow_entry in flow_entries:
                        dpid = flow_entry.get("dpid")
                        if dpid is not None:
                            dpid_int = int(dpid) if isinstance(dpid, str) else dpid
                            if dpid_int not in connected_dpids:
                                logger.warning(f"跳过不存在的交换机 dpid={dpid}")
                                continue
                        match = flow_entry.get("match", {})
                        if match:
                            match = dict(match)
                            for key in ("ipv4_src", "ipv4_dst"):
                                if key in match and isinstance(match[key], str):
                                    val = str(match[key]).strip().lower()
                                    if val in host_to_ip:
                                        match[key] = host_to_ip[val]
                            flow_entry["match"] = match
                        # DENY 时 OpenFlow 需要明确丢弃：无 OUTPUT 即丢弃，但部分 Ryu 要求至少一个 action，用空列表尝试
                        if not flow_entry.get("actions") and flow_entry.get("priority", 0) > 0:
                            pass  # 保持 actions=[] 表示丢弃
                        if ryu.install_flow_entry(flow_entry):
                            deployed_count += 1
                    
                    deployment_result = {
                        "success": deployed_count > 0,
                        "deployed_flows": deployed_count,
                        "total_flows": len(flow_entries)
                    }
                    logger.info(f"策略部署结果: {deployment_result}")
                else:
                    deployment_result = {
                        "success": False,
                        "error": "无法连接到Ryu控制器"
                    }
            except Exception as e:
                logger.error(f"策略部署失败: {e}", exc_info=True)
                deployment_result = {
                    "success": False,
                    "error": str(e)
                }
        
        # 恢复原始配置（如果修改过）
        if request.model_name:
            if original_model_name is not None:
                workflow.config["agents"]["model_name"] = original_model_name
            else:
                # 如果原来没有配置，删除该键
                workflow.config["agents"].pop("model_name", None)
            agent_config = workflow.config.get("agents", {})
            workflow.translation_agent = IntentTranslationAgent(config=agent_config)
            workflow.repair_agent = ConflictRepairAgent(
                knowledge_base=workflow.knowledge_base,
                config=agent_config
            )
        
        # 转换为响应模型
        policy_responses = [_policy_to_dict(p) for p in final_policies]
        conflict_responses = [_conflict_to_dict(c) for c in remaining_conflicts]
        
        deployable = len(remaining_conflicts) == 0
        return WorkflowResponse(
            policies=policy_responses,
            conflicts=conflict_responses,
            success=deployable,
            message=f"工作流执行完成 [intent_id={intent_id}]，生成 {len(final_policies)} 个策略，剩余 {len(remaining_conflicts)} 个冲突；意图层可部署: {deployable}",
            deployment=deployment_result,
            intent_id=intent_id,
        )
    except Exception as e:
        logger.error(f"工作流执行失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/repair", response_model=WorkflowResponse)
async def repair_conflicts(request: RepairRequest):
    """
    冲突修复API
    
    基于冲突报告修复策略
    """
    try:
        workflow = get_workflow()
        logger.info(f"收到冲突修复请求: {len(request.conflicts)} 个冲突")
        
        # 转换字典为对象
        from core.policy.models import Policy
        from core.detection.engine import ConflictReport, ConflictType
        
        policies = [Policy(**p) for p in request.policies]
        conflicts = [_dict_to_conflict(c) for c in request.conflicts]
        
        # 执行修复
        repaired_policies = workflow.repair_agent.execute(policies, conflicts)
        
        # 验证修复结果
        is_fixed, remaining_conflicts = workflow.detection_agent.verify_fix(repaired_policies)
        
        # 转换为响应模型
        policy_responses = [_policy_to_dict(p) for p in repaired_policies]
        conflict_responses = [_conflict_to_dict(c) for c in remaining_conflicts]
        
        iid = repaired_policies[0].intent_id if repaired_policies else None
        return WorkflowResponse(
            policies=policy_responses,
            conflicts=conflict_responses,
            success=is_fixed,
            message="冲突修复完成" if is_fixed else f"仍有 {len(remaining_conflicts)} 个冲突未解决",
            intent_id=iid,
        )
    except Exception as e:
        logger.error(f"冲突修复失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/verify", response_model=Dict[str, Any])
async def verify_policies(request: VerificationRequest):
    """
    策略验证API
    
    验证策略是否有效（无冲突）
    """
    try:
        workflow = get_workflow()
        logger.info(f"收到策略验证请求: {len(request.policies)} 个策略")
        
        # 转换字典为Policy对象
        from core.policy.models import Policy
        policies = [Policy(**p) for p in request.policies]
        
        # 执行验证
        is_valid, conflicts = workflow.detection_agent.verify_fix(policies)
        
        # 转换为响应模型
        conflict_responses = [_conflict_to_dict(c) for c in conflicts]
        
        return {
            "is_valid": is_valid,
            "conflicts": conflict_responses,
            "conflict_count": len(conflicts),
            "success": True
        }
    except Exception as e:
        logger.error(f"策略验证失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/test-policies")
async def get_test_policies():
    """
    获取测试策略API
    
    返回预设的有冲突的策略用于测试
    """
    from core.policy.models import Policy, MatchPredicate, Action
    
    policies = [
        Policy(
            policy_id="policy_1",
            match=MatchPredicate(
                src_ip="192.168.1.0/24",
                dst_port=(80, 80),
                protocol="TCP"
            ),
            action=Action.ALLOW,
            scope={"switch_1", "switch_2"},
            priority=200,
            description="允许租户A访问HTTP服务"
        ),
        Policy(
            policy_id="policy_2",
            match=MatchPredicate(
                src_ip="192.168.1.0/24",
                dst_port=(80, 80),
                protocol="TCP"
            ),
            action=Action.DENY,
            scope={"switch_1", "switch_2"},
            priority=300,
            description="拒绝租户A访问HTTP服务（安全策略）"
        ),
        Policy(
            policy_id="policy_3",
            match=MatchPredicate(
                src_ip="192.168.3.0/24",
                protocol="TCP"
            ),
            action=Action.QOS,
            scope={"switch_1"},
            priority=200,
            resource_constraints={"bandwidth_mbps": 50},
            description="限制租户C带宽为50Mbps"
        ),
        Policy(
            policy_id="policy_4",
            match=MatchPredicate(
                src_ip="192.168.4.0/24",
                protocol="TCP"
            ),
            action=Action.QOS,
            scope={"switch_1"},
            priority=150,
            resource_constraints={"bandwidth_mbps": 60},
            description="限制租户D带宽为60Mbps"
        ),
    ]
    
    policy_responses = [_policy_to_dict(p) for p in policies]
    
    return {
        "policies": policy_responses,
        "count": len(policies),
        "success": True
    }


# ==================== 辅助函数 ====================

def _policy_to_dict(policy) -> Dict[str, Any]:
    """将Policy对象转换为字典"""
    from core.policy.models import Policy
    
    result = {
        "intent_id": getattr(policy, "intent_id", None),
        "policy_id": policy.policy_id,
        "action": policy.action.value,
        "scope": list(policy.scope),
        "priority": policy.priority,
        "resource_constraints": policy.resource_constraints,
        "description": policy.description,
    }
    
    # 匹配条件
    match_dict = {}
    if policy.match.src_ip:
        match_dict["src_ip"] = policy.match.src_ip
    if policy.match.dst_ip:
        match_dict["dst_ip"] = policy.match.dst_ip
    if policy.match.src_port:
        match_dict["src_port"] = list(policy.match.src_port)
    if policy.match.dst_port:
        match_dict["dst_port"] = list(policy.match.dst_port)
    if policy.match.protocol:
        match_dict["protocol"] = policy.match.protocol
    if policy.match.dscp is not None:
        match_dict["dscp"] = policy.match.dscp
    if policy.match.vlan_id is not None:
        match_dict["vlan_id"] = policy.match.vlan_id
    
    result["match"] = match_dict
    
    # 时间窗口
    if policy.time_window:
        result["time_window"] = {
            "start_time": policy.time_window.start_time.isoformat(),
            "end_time": policy.time_window.end_time.isoformat(),
        }
    
    return result


def _conflict_to_dict(conflict) -> Dict[str, Any]:
    """将ConflictReport对象转换为字典"""
    return {
        "conflict_type": conflict.conflict_type.value,
        "policy_ids": conflict.policy_ids,
        "severity": conflict.severity,
        "description": conflict.description,
        "details": conflict.details or {},
    }


def _dict_to_conflict(data: Dict[str, Any]):
    """将字典转换为ConflictReport对象"""
    from core.detection.engine import ConflictReport, ConflictType
    
    return ConflictReport(
        conflict_type=ConflictType(data["conflict_type"]),
        policy_ids=data["policy_ids"],
        severity=data.get("severity", "MEDIUM"),
        description=data.get("description", ""),
        details=data.get("details", {}),
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

