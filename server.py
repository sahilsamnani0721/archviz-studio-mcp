from pathlib import Path
import asyncio, json, inspect, base64
from mcp.server import Server, NotificationOptions
from mcp.server.stdio import stdio_server
from mcp.types import Tool,ImageContent,TextContent
from pydantic import create_model,ConfigDict
from kit import TOOLS,ROOT,load_category
from bridge import request

app=Server("Archviz Studio")
enabled={"core"}
models={n:create_model(n,__config__=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False),
    **{p.name:(p.annotation,p.default) for p in inspect.signature(f).parameters.values()}) for n,f in TOOLS.items()}
@app.list_tools()
async def catalog():
    return [Tool(name=n,description=f.__doc__,inputSchema=models[n].model_json_schema()) for n,f in TOOLS.items() if f.group in enabled]

async def invoke(n,p):
    try:
        f=TOOLS[n]
        if f.group not in enabled:raise ValueError("Call load_category first")
        p=models[n](**p).model_dump()
        if n=="build_reference" and p["dry_run"]:p["image_base64"]=""
        if n=="load_category":
            data=dict(tool=n,**f(**p))
            c=p["category"]
            if c!="all" and c not in data["categories"]:raise ValueError(str(data))
            enabled.update(data["categories"] if c=="all" else [c])
        else:
            if n in ("inspect_reference","build_reference") and not p.get("dry_run"):
                import reference_pipeline as ref
                report=await asyncio.to_thread(ref.prepare,p)
                if n=="inspect_reference":
                    return dict(ok=True,data=dict(tool=n,**report),warnings=[],error=None)
                p["image_base64"]=""
                p["_analysis"]=report
            import library
            if not (library.HOME/"bridge.token").exists():raise RuntimeError("Start Blender with the Studio connector first")
            data=await asyncio.to_thread(request,"blender",n,p,900)
        return dict(ok=True,data=data,warnings=data.pop("warnings",[]),error=None)
    except Exception as exc:
        return dict(ok=False,data=None,warnings=[],error=str(exc))
@app.call_tool(validate_input=False)
async def call(n,p):
    r=await invoke(n,p)
    if n=="load_category" and r["ok"]:await app.request_context.session.send_tool_list_changed()
    blocks=[TextContent(type="text",text=json.dumps(r))]
    if r["ok"] and "preview" in r["data"]:

        for key in ("preview","detail"):
            if key in r["data"]:
                path=__import__("library").HOME/"previews"/Path(r["data"][key]).name
                blocks.append(ImageContent(type="image",mimeType="image/png",data=base64.b64encode(path.read_bytes()).decode()))
    return blocks,r
async def main():
    async with stdio_server() as (i,o):
        await app.run(i,o,app.create_initialization_options(notification_options=NotificationOptions(tools_changed=True)))
if __name__=="__main__":asyncio.run(main())


