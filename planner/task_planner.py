"""
Task Planner for JARVIS.
Breaks down complex commands into executable steps.
"""

import asyncio
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


class StepStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class PlanStep:
    """A single step in a plan."""
    id: str
    description: str
    action: str  # subsystem.action
    parameters: Dict[str, Any]
    depends_on: List[str] = field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    result: Any = None
    error: str = ""


@dataclass
class ExecutionPlan:
    """A complete execution plan."""
    id: str
    original_command: str
    steps: List[PlanStep]
    status: StepStatus = StepStatus.PENDING
    current_step: int = 0


class TaskPlanner:
    """Plans and decomposes complex tasks."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self._llm = None
        self._initialized = False
        self._plan_counter = 0

    def set_llm(self, llm) -> None:
        self._llm = llm

    async def initialize(self) -> bool:
        self._initialized = True
        logger.info("Task planner initialized")
        return True

    async def create_plan(self, command: str, intent_result: Dict) -> ExecutionPlan:
        """Create an execution plan from a command."""
        self._plan_counter += 1
        plan_id = f"plan_{self._plan_counter}"
        
        # Simple commands - single step
        if intent_result.get('intent') != 'compound':
            step = PlanStep(
                id=f"{plan_id}_step_1",
                description=intent_result.get('description', command),
                action=intent_result.get('action', ''),
                parameters=intent_result.get('parameters', {})
            )
            return ExecutionPlan(
                id=plan_id,
                original_command=command,
                steps=[step]
            )

        # Complex command - use LLM to decompose
        if self._llm:
            return await self._decompose_with_llm(command, plan_id)
        
        # Fallback: treat as single step
        return ExecutionPlan(
            id=plan_id,
            original_command=command,
            steps=[PlanStep(
                id=f"{plan_id}_step_1",
                description=command,
                action="llm.reason",
                parameters={"prompt": command}
            )]
        )

    async def _decompose_with_llm(self, command: str, plan_id: str) -> ExecutionPlan:
        """Use LLM to break down complex command."""
        prompt = f"""Break down this command into sequential steps. Return JSON array only.

Command: "{command}"

Available actions:
- mac_control.open_app, mac_control.close_app, mac_control.switch_to_app
- browser_control.navigate, browser_control.search_web, browser_control.new_tab, browser_control.click_element, browser_control.get_page_content
- music_control.play, music_control.pause, music_control.next_track
- file_manager.find_files, file_manager.create_folder, file_manager.read_file, etc.

Format: [{{"description": "...", "action": "subsystem.action", "parameters": {{}}, "depends_on": []}}]"""

        try:
            response = await self._llm.quick_response(prompt, max_tokens=500)
            import json
            steps_data = json.loads(response)
            
            steps = []
            for i, step_data in enumerate(steps_data):
                step = PlanStep(
                    id=f"{plan_id}_step_{i+1}",
                    description=step_data.get('description', ''),
                    action=step_data.get('action', ''),
                    parameters=step_data.get('parameters', {}),
                    depends_on=step_data.get('depends_on', [])
                )
                steps.append(step)
            
            return ExecutionPlan(
                id=plan_id,
                original_command=command,
                steps=steps
            )
        except Exception as e:
            logger.error(f"LLM plan decomposition failed: {e}")
            # Fallback single step
            return ExecutionPlan(
                id=plan_id,
                original_command=command,
                steps=[PlanStep(
                    id=f"{plan_id}_step_1",
                    description=command,
                    action="llm.reason",
                    parameters={"prompt": command}
                )]
            )

    async def execute_plan(self, plan: ExecutionPlan, subsystems: Dict) -> Dict[str, Any]:
        """Execute a plan step by step."""
        plan.status = StepStatus.RUNNING
        results = {}
        
        for i, step in enumerate(plan.steps):
            plan.current_step = i
            
            # Check dependencies
            for dep_id in step.depends_on:
                dep_step = next((s for s in plan.steps if s.id == dep_id), None)
                if dep_step and dep_step.status != StepStatus.COMPLETED:
                    step.status = StepStatus.FAILED
                    step.error = f"Dependency {dep_id} not completed"
                    break
            
            if step.status == StepStatus.FAILED:
                results[step.id] = {"success": False, "error": step.error}
                continue
            
            step.status = StepStatus.RUNNING
            logger.info(f"Executing step {i+1}/{len(plan.steps)}: {step.description}")
            
            try:
                result = await self._execute_step(step, subsystems, results)
                step.result = result
                step.status = StepStatus.COMPLETED if result.get('success', False) else StepStatus.FAILED
                step.error = result.get('error', '')
                results[step.id] = result
                
                if step.status == StepStatus.FAILED:
                    logger.warning(f"Step failed: {step.error}")
                    # Could implement retry or continue logic here
                    
            except Exception as e:
                step.status = StepStatus.FAILED
                step.error = str(e)
                results[step.id] = {"success": False, "error": str(e)}
                logger.exception(f"Step execution error: {e}")

        # Determine overall status
        if all(s.status == StepStatus.COMPLETED for s in plan.steps):
            plan.status = StepStatus.COMPLETED
        elif any(s.status == StepStatus.FAILED for s in plan.steps):
            plan.status = StepStatus.FAILED
        else:
            plan.status = StepStatus.COMPLETED  # Partial success

        return {
            "plan_id": plan.id,
            "status": plan.status.value,
            "steps_completed": sum(1 for s in plan.steps if s.status == StepStatus.COMPLETED),
            "steps_failed": sum(1 for s in plan.steps if s.status == StepStatus.FAILED),
            "results": results
        }

    async def _execute_step(self, step: PlanStep, subsystems: Dict, previous_results: Dict) -> Dict:
        """Execute a single plan step."""
        action = step.action
        params = step.parameters.copy()
        
        # Resolve parameter references from previous results
        params = self._resolve_params(params, previous_results)
        
        # Parse action: subsystem.method
        if '.' not in action:
            return {"success": False, "error": f"Invalid action format: {action}"}
        
        subsystem_name, method_name = action.split('.', 1)
        subsystem = subsystems.get(subsystem_name)
        
        if not subsystem:
            return {"success": False, "error": f"Subsystem not found: {subsystem_name}"}
        
        method = getattr(subsystem, method_name, None)
        if not method:
            return {"success": False, "error": f"Method not found: {method_name}"}
        
        # Execute
        try:
            if asyncio.iscoroutinefunction(method):
                result = await method(**params)
            else:
                result = method(**params)
            
            # Normalize result
            if hasattr(result, 'success'):
                return {
                    "success": result.success,
                    "message": getattr(result, 'message', ''),
                    "data": getattr(result, 'data', None),
                    "error": getattr(result, 'error', '')
                }
            elif isinstance(result, dict):
                return result
            else:
                return {"success": True, "data": result}
                
        except Exception as e:
            return {"success": False, "error": str(e)}

    def _resolve_params(self, params: Dict, previous_results: Dict) -> Dict:
        """Resolve parameter references like {{step_id.field}}."""
        resolved = {}
        for key, value in params.items():
            if isinstance(value, str) and value.startswith('{{') and value.endswith('}}'):
                ref = value[2:-2]
                # Format: step_id.field
                if '.' in ref:
                    step_id, field = ref.split('.', 1)
                    if step_id in previous_results:
                        step_result = previous_results[step_id]
                        if isinstance(step_result, dict) and 'data' in step_result:
                            data = step_result['data']
                            if isinstance(data, dict):
                                resolved[key] = data.get(field, value)
                            else:
                                resolved[key] = value
                        else:
                            resolved[key] = value
                    else:
                        resolved[key] = value
                else:
                    resolved[key] = value
            else:
                resolved[key] = value
        return resolved

    async def shutdown(self) -> None:
        self._initialized = False