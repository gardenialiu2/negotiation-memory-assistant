import hashlib
from app.provider import PROMPT, PROMPT_VERSION
def ledger_run_metadata(provider):
    return {"model":provider.model,"mode":provider.mode,"prompt_version":PROMPT_VERSION,"prompt_sha256":hashlib.sha256(PROMPT.encode()).hexdigest(),"generation_settings":{"response_format":"json_object","max_output_tokens":7000,"temperature":"provider_default"}}
