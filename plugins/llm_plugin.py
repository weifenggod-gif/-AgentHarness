from llm_client import call_api, call_api_full

class LLMService:
    def call(self, cfg, messages):
        return call_api(cfg, messages)

    def call_full(self, cfg, messages):
        """带用量信息的调用，供需要计费的界面使用。"""
        return call_api_full(cfg, messages)

def setup(ctx):
    ctx.provide("llm", LLMService())
    ctx.log.info("LLM 服务已就绪")
