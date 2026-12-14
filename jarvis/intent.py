"""An explicit, isolated Ollama tool proposal. It cannot execute or authorise."""
import json
from . import runtime as rt

def propose(text,allowed):
    text=rt.validate_text(text)
    if not allowed:
        return None
    identity=rt.model_identity()
    payload={"model":rt.MODEL,"stream":False,"think":False,
             "messages":[{"role":"system","content":
                 "Interpret the operator's explicitly requested desktop operation. "
                 "Call propose_operation once only when the intent clearly matches an allowed capability. "
                 "If unclear, unsupported, hypothetical, or merely conversational, do not call a tool. "
                 "A tool call is a proposal, not execution or permission. Never invent a capability."},
                 {"role":"user","content":text}],
             "tools":[{"type":"function","function":{"name":"propose_operation",
                      "description":"Propose one named operation for separate operator approval.",
                      "parameters":{"type":"object","properties":{"capability":{"type":"string","enum":sorted(allowed)}},
                                    "required":["capability"],"additionalProperties":False}}}],
             "options":{"num_ctx":4096,"num_predict":160,"temperature":0.1}}
    response=rt.api("/api/chat",payload)
    if rt.model_identity()!=identity:
        raise RuntimeError("Model identity changed")
    if response.get("done") is not True or response.get("done_reason")!="stop":
        return None
    message=response.get("message")
    if not isinstance(message,dict):
        return None
    calls=message.get("tool_calls",[])
    if not isinstance(calls,list) or len(calls)!=1 or not isinstance(calls[0],dict):
        return None
    function=calls[0].get("function")
    if not isinstance(function,dict) or function.get("name")!="propose_operation":
        return None
    args=function.get("arguments")
    if not isinstance(args,dict) or set(args)!={"capability"}:
        return None
    capability=args["capability"]
    return capability if isinstance(capability,str) and capability in allowed else None
