from config import load_config, ensure_dirs

def setup(ctx):
    ensure_dirs()
    cfg = load_config()
    ctx.provide("config", cfg)
    ctx.log.info("config 插件已就绪")