import unittest,tempfile,os,sys,asyncio,subprocess,json,time
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageStat
import server,bridge
from kit import ROOT,TOOLS
from security import AuthManager
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

class Studio(unittest.TestCase):
    def test_catalog(self):
        for n,f in TOOLS.items():
            with self.subTest(tool=n):
                self.assertIn(n+"()",f.__doc__)
                self.assertIn("cm",f.__doc__)
                self.assertIn("Result example",f.__doc__)
                server.models[n]()
        self.assertFalse(asyncio.run(server.invoke("inspect_scene",{"bad":1}))["ok"])
    @unittest.skipIf(os.getenv("STUDIO_CORE_ONLY")=="1","Blender is tested separately")
    def test_live(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp,patch.dict(os.environ,ARCHVIZ_BRIDGE=tmp):
            base=Path(tmp)
            for asset in ['wood','vase']:
                folder=base/'assets/local'/asset
                folder.mkdir(parents=True)
                (folder/'asset.json').write_text(json.dumps(dict(id=asset,source='local',licence='owned',author='Fixture',url='local')))
            for k,col in dict(Color=(149,89,44),NormalGL=(128,128,255),Roughness=(128,)*3,Metallic=(0,)*3,Displacement=(128,)*3).items():
                Image.new("RGB",(32,32),col).save(base/'assets/local/wood'/(k+'.png'))
            bridge._auth=AuthManager()
            exe=os.getenv("BLENDER",r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")
            with open(base/'log','w') as log:
                proc=subprocess.Popen([exe,"-b","--factory-startup","--python-exit-code","1","-P",str(ROOT/'fixture.py')],stdout=log,stderr=log)
                try:
                    for _ in range(200):
                        if (base/'bridge.token').exists() or proc.poll()!=None:break
                        time.sleep(.05)
                    self.assertTrue((base/'bridge.token').exists())
                    asyncio.run(asyncio.wait_for(self.suite(base),120))
                    (base/'done').touch()
                    self.assertEqual(proc.wait(90),0)
                    if os.getenv("STUDIO_RENDER")!="1":return
                    im=Image.open(base/'test.png').convert('RGB')
                    self.assertGreater(ImageStat.Stat(im.convert('L')).stddev[0],8)
                    if os.getenv("PHASE"):
                        Path("proof").mkdir(exist_ok=True)
                        im.save("proof/"+os.environ["PHASE"]+".png")
                except:
                    proc.kill() if proc.poll()==None else None
                    proc.wait()
                    print((base/'log').read_text(errors='replace')[-900:])
                    raise
    async def suite(self,base):
        params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'server.py')],env=dict(os.environ))
        async with stdio_client(params) as streams,ClientSession(*streams) as c:
            await c.initialize()
            self.assertLessEqual(len((await c.list_tools()).tools),21)
            async def call(n,**kw):
                r=await c.call_tool(n,kw)
                d=r.structuredContent
                self.assertTrue(d and d['ok'],(n,str(r.content)[:400]))
                return d['data']
            await call('load_category')
            self.assertEqual(len((await c.list_tools()).tools),len(TOOLS))
            for n,f in TOOLS.items():
                if n=="load_category" or (n=="render_scene" and os.getenv("STUDIO_RENDER")!="1"):continue
                with self.subTest(tool=n):
                    d=await call(n)
                    self.assertEqual(d['tool'],n)
                    if n=="measure_object":self.assertEqual(d['max_cm'],[100]*3)
                    if n=="transform_object":self.assertAlmostEqual(d['changed']['Block']['max_cm'][2],90)
                    if n=="delete_object":
                        self.assertIn("Twin",(await call("list_objects"))["objects"])
                        await call(n,dry_run=False)
                        self.assertNotIn("Twin",(await call("list_objects"))["objects"])
                        await call("undo_change",dry_run=False)
                        self.assertIn("Twin",(await call("list_objects"))["objects"])
                    if n=="restore_checkpoint":await call(n,dry_run=False)

                    if n=="build_room":
                        self.assertEqual(d["walls"],4)
                        self.assertEqual(d["changed"]["Floor"]["max_cm"],[300,250,0])
                        await call("build_opening",kind="door",base_cm=[-300,40,0],yaw_deg=90,width_cm=95,height_cm=215)
                    if n=="build_furniture":
                        self.assertGreater(d["parts"],10)
                        for i,k in enumerate(["bed","table","chair","wardrobe","cabinet"]):
                            await call(n,kind=k,base_cm=[800,400*i,0])
                    if n=="build_structure":
                        for k in ["rail","column","beam","skirting","cove"]:await call(n,kind=k)
                    if n=="build_exterior":self.assertIn("Garden",d["changed"])
                    if n=="inspect_topology":
                        self.assertEqual((d["parts"],d["non_manifold"]),(1,0))
                    if n=="repair_mesh":
                        fixed=await call(n,dry_run=False)
                        self.assertEqual(fixed["after"]["ngons"],0)
                        await call("bevel_edges",name="Lounge.Foot",radius_cm=.2)

                    if n=="apply_textures":self.assertEqual(len(d['maps']),5)
                    if n=="auto_material":self.assertNotIn("preview",d)
                    if n=="report_licences":self.assertGreaterEqual(len(d["records"]),2)
                    if n=="import_model":self.assertGreater(d["objects"],0)
                    if n=="add_lighting":self.assertEqual(len(d["lights"]),3)
                    if n=="render_scene":
                        with Image.open(base/"previews"/d["preview"]) as im:self.assertEqual(im.size,(480,320))
                        final=await call(n,width=128,height=96,samples=2,final=True)
                        self.assertTrue(Path(final["path"]).is_file())
                    if n=="build_character":self.assertEqual(d["bones"],15)
                    if n=="animate_camera":self.assertEqual(d["points"],3)
                    if n=="create_cloth":
                        self.assertGreater(d["pins"],20)
                        self.assertEqual((await call(n,preset="sheet"))["pins"],0)
                        self.assertGreater((await call(n,preset="flag"))["pins"],0)

                    if n=="inspect_reference":self.assertIn("palette",d)
                    if n=="build_reference":
                        self.assertGreater(d["meshes"],20)
                        actor=await call(n,kind="character",height_cm=178)
                        self.assertGreater(actor["meshes"],15)
                    if n=="audit_scene":self.assertGreater(len(d["meshes"]),15)

