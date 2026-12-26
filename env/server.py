import os
from fastapi import FastAPI, HTTPException
from typing import Dict, Any, Optional

from .gatekeeper_env import GatekeeperEnv
from .models import ActionModel
from .progress import ATTACKS, describe_progress

# --- FastAPI Initialization ---
app = FastAPI(title="Gatekeeper OpenEnv Server")
env = GatekeeperEnv()

@app.post("/reset")
async def reset(task: Optional[str] = None):
    """Reset the environment, optionally for a single task such as task2_ddos."""
    try:
        return await env.reset(task)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/step")
async def step(action: ActionModel):
    """Apply an action and receive state/reward feedback."""
    try:
        return await env.step(action)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/state")
async def get_state():
    """Access the ground-truth internal environment state."""
    return env.state()

@app.get("/health")
async def health():
    """Environment health and readiness check."""
    return {"status": "healthy", "env": "gatekeeper"}

import gradio as gr

# --- Gradio Web UI ---
with gr.Blocks(title="Gatekeeper Demo", theme=gr.themes.Soft(primary_hue="blue", secondary_hue="slate")) as demo:
    gr.Markdown(
        """
        <div style="text-align: center;">
            <h1>🛡️ Gatekeeper - OpenEnv Cybersecurity Demo</h1>
            <p>Interactive Web Application Firewall (WAF) Simulator to train and evaluate RL agents against DoS/DDoS computational attacks.</p>
        </div>
        """
    )
    
    # Gradio gives each visitor their own copy, separate from the API's environment.
    session_env = gr.State(GatekeeperEnv())

    with gr.Row():
        with gr.Column(scale=1):
            with gr.Group():
                gr.Markdown("### 📡 Security Control Panel")
                attack = gr.Dropdown(
                    choices=list(ATTACKS),
                    label="Attack",
                    value="Brute force",
                    info="Changing the attack starts a new episode."
                )
                action_type = gr.Dropdown(
                    choices=["noop", "block_ip", "rate_limit_ip", "rate_limit_path", "enable_challenge", "add_waf_rule", "whitelist_ip", "clear_actions"], 
                    label="Action Type", 
                    value="noop",
                    info="Select the mitigation action to apply in the simulation."
                )
                ip_param = gr.Textbox(
                    label="Target Entity (Optional)", 
                    placeholder="e.g. 10.0.0.5 or /login",
                    info="Specify the IP address or endpoint path to apply the action onto."
                )
                
            with gr.Row():
                step_btn = gr.Button("▶ Step Environment", variant="primary", scale=2)
                reset_btn = gr.Button("🔄 Reset Episode", variant="secondary", scale=1)
                
            progress = gr.Markdown()

            with gr.Accordion("ℹ️ How to Use", open=False):
                gr.Markdown(
                    """
                    1. **Attack:** Choose which attack to defend against. **Reset Episode** starts it again.
                    2. **Select Action:** Choose a WAF mitigation strategy from the dropdown. 
                        - `noop`: Monitor traffic without intervention.
                        - `block_ip`: Completely blocks an IP address.
                        - `rate_limit_ip`: Throttles requests from a specific IP.
                        - `rate_limit_path`: Throttles all requests to a specific path.
                        - `enable_challenge`: Forces a CAPTCHA challenge for a source.
                        - `add_waf_rule`: Dynamically deploy a firewall rule.
                        - `whitelist_ip`: Explicitly trust an IP to bypass limits.
                        - `clear_actions`: Flush active mitigation rules to factory state.
                    3. **Target Entity:** Enter the suspicious IP or endpoint, if your action requires a target.
                    4. **Step Environment:** Apply the action and advance the simulation by one step. Your score updates after each step.
                    """
                )
                
        with gr.Column(scale=2):
            with gr.Tabs():
                with gr.TabItem("📊 Observation & Reward"):
                    result_json = gr.JSON(label="Last Step Output")
                with gr.TabItem("⚙️ Internal State"):
                    state_json = gr.JSON(label="Full Environment Dump")

    def as_json(result):
        return {**result, "observation": result["observation"].model_dump()}

    def page_outputs(visitor_env, result):
        return (
            visitor_env,
            describe_progress(visitor_env),
            as_json(result),
            visitor_env.state().model_dump(),
        )

    async def do_reset(visitor_env, attack_label):
        result = await visitor_env.reset(ATTACKS[attack_label])
        return page_outputs(visitor_env, result)

    async def do_step(visitor_env, attack_label, act_type, ip):
        if visitor_env.state() is None:
            await visitor_env.reset(ATTACKS[attack_label])
        if visitor_env.is_done:
            gr.Info("This episode has finished. Reset it to play again.")
            return gr.skip(), gr.skip(), gr.skip(), gr.skip()

        target = (ip or "").strip()
        params = {}
        if target and act_type == "add_waf_rule":
            params = {"field": "path" if target.startswith("/") else "ip", "pattern": target}
        elif target:
            params = {"target": target}
        action = ActionModel(action_type=act_type, parameters=params)
        result = await visitor_env.step(action)
        if result["info"]["action_error"]:
            gr.Warning(f"Action had no effect: {result['info']['action_error']}")
        return page_outputs(visitor_env, result)

    outputs = [session_env, progress, result_json, state_json]
    step_btn.click(do_step, inputs=[session_env, attack, action_type, ip_param], outputs=outputs)
    gr.on(
        [demo.load, reset_btn.click, attack.change],
        do_reset,
        inputs=[session_env, attack],
        outputs=outputs,
    )

app = gr.mount_gradio_app(app, demo, path="/")
