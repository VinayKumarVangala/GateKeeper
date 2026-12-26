import asyncio
import random
import logging
from typing import Dict, Any, Tuple, List, Optional
from .models import ObservationModel, ActionModel, StateModel
from .traffic_generator import TrafficGenerator
from .reward_engine import RewardEngine
from .rules import add_rule, apply_rules, build_rule

# --- Logging Configuration ---
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("gatekeeper")

class GatekeeperEnv:
    """
    Highly-optimized OpenEnv for Cybersecurity simulation.
    Efficient Rule Filtering, Structured Logging, and Step Orchestration.
    """

    MAX_STEPS = 300
    TASK_STEPS = 50
    TASK_MODES = {
        "task1_bruteforce": "bruteforce",
        "task2_ddos": "ddos",
        "task3_multivector": "multivector",
    }

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.traffic_gen = TrafficGenerator(seed=seed)
        self.reward_engine = RewardEngine()
        self._state: Optional[StateModel] = None
        self.is_done = False
        self.task: Optional[str] = None
        self.rule_random = random.Random(seed)

    async def reset(self, task: Optional[str] = None) -> Dict[str, Any]:
        """
        Resets the simulation and returns initial observation.

        With a task id, every step runs that task's attack for TASK_STEPS steps.
        Without one, the full 300-step progression runs.
        """
        if task is not None and task not in self.TASK_MODES:
            raise ValueError(f"Unknown task: {task}")
        try:
            self.traffic_gen = TrafficGenerator(seed=self.seed)
            self.reward_engine = RewardEngine()
            self.rule_random = random.Random(self.seed)
            self.task = task
            
            self._state = StateModel(
                raw_logs=[],
                aggregated_stats={},
                active_mitigations=[],
                attack_flags={"bruteforce": False, "ddos": False, "multivector": False},
                current_step=0
            )
            self.is_done = False
            
            # Use normal mode for initial bootstrap logs
            initial_logs = self.traffic_gen.step(mode="normal")
            observation = self._build_observation(initial_logs)
            
            return {
                "observation": observation,
                "reward": 0.0,
                "done": False,
                "info": {"step": 0, "mode": "normal"}
            }
        except Exception as e:
            logger.error(f"Failed to reset environment: {e}")
            raise

    def _get_current_mode(self) -> str:
        """Determines traffic phase from the task, or from stepwise progression."""
        if self.task:
            return self.TASK_MODES[self.task]
        step = self._state.current_step
        if step < 100: return "normal"
        if step < 200: return "bruteforce"
        if step < 250: return "ddos"
        return "multivector"

    async def step(self, action: ActionModel) -> Dict[str, Any]:
        """Execution: Traffic -> Filter -> Reward -> Obs."""
        if self._state is None:
            raise RuntimeError("Environment has not been reset().")

        try:
            # 1. Increment Step
            self._state.current_step += 1
            mode = self._get_current_mode()
            
            # Log key stepwise metadata
            logger.info(f"Step {self._state.current_step} | Mode: {mode}")
            logger.info(f"Action Recv: {action.action_type}")
            
            # 2. Get Raw Traffic
            action_error = self._update_rules(action)
            raw_logs = self.traffic_gen.step(mode=mode)
            if not raw_logs:
                # Handle edge case for empty traffic step
                return {
                    "observation": self._build_observation([]),
                    "reward": 0.0,
                    "done": self.is_done,
                    "info": {"step": self._state.current_step, "mode": mode, "action_error": action_error}
                }
            
            # Use shallow copy for efficiency
            original_logs = list(raw_logs)
            
            # 3. Filter Traffic via Action Engine
            processed_logs = apply_rules(self._state.active_mitigations, raw_logs, self.rule_random)
            
            # 4. State Update
            self._state.raw_logs.extend(processed_logs)
            self._state.attack_flags = {
                "bruteforce": mode == "bruteforce",
                "ddos": mode == "ddos",
                "multivector": mode == "multivector"
            }
            
            # 5. Reward Computation
            reward = self.reward_engine.compute_reward(
                original_logs=original_logs,
                processed_logs=processed_logs,
                state=self._state
            )
            logger.info(f"Step Reward: {reward}")
            
            self._state.step_history.append({
                "step": self._state.current_step, "mode": mode, **self.reward_engine.last_outcome
            })
            
            # Update metric stats
            self._state.aggregated_stats = self.reward_engine.get_metrics()
            
            # 6. Build Feedback
            observation = self._build_observation(processed_logs)
            max_steps = self.TASK_STEPS if self.task else self.MAX_STEPS
            self.is_done = self._state.current_step >= max_steps
            
            return {
                "observation": observation,
                "reward": reward,
                "done": self.is_done,
                "info": {"step": self._state.current_step, "mode": mode, "action_error": action_error}
            }
        except Exception as e:
            logger.error(f"Error in simulation step {self._state.current_step}: {e}")
            raise

    def state(self) -> StateModel:
        """Returns internal ground truth state."""
        return self._state

    def _cleanup_expired_rules(self):
        """Removes expired mitigation policies."""
        current = self._state.current_step
        self._state.active_mitigations = [
            r for r in self._state.active_mitigations if r["expires_at"] > current
        ]

    def _update_rules(self, action: ActionModel) -> Optional[str]:
        """Applies the action to the active rules. Returns why it had no effect, if it had none."""
        self._cleanup_expired_rules()

        if action.action_type == "noop":
            return None
        if action.action_type == "clear_actions":
            self._state.active_mitigations = []
            return None

        try:
            rule = build_rule(action.action_type, action.parameters, self._state.current_step)
        except ValueError as e:
            return str(e)
        self._state.active_mitigations = add_rule(self._state.active_mitigations, rule)
        return None

    def _build_observation(self, logs: List[Dict[str, Any]]) -> ObservationModel:
        """Efficiently compiles aggregation stats into an ObservationModel."""
        from collections import Counter
        # O(N) counts for both IPs and paths
        ip_counts = Counter(l["ip"] for l in logs)
        path_counts = Counter(l["path"] for l in logs)
        error_counts = Counter(l["ip"] for l in logs if l["status"] >= 400)

        error_rates = {ip: (error_counts[ip] / c) for ip, c in ip_counts.items()}
        # Threshold for volume-based anomalies
        V_THR = 50.0
        anomaly_scores = {ip: min(1.0, (c / V_THR) + error_rates.get(ip, 0)) for ip, c in ip_counts.items()}

        return ObservationModel(
            traffic_summary=dict(ip_counts),
            endpoint_summary=dict(path_counts),
            error_rates=error_rates,
            anomaly_scores=anomaly_scores,
            active_rules=list(self._state.active_mitigations),
            timestamp=self._state.current_step
        )
