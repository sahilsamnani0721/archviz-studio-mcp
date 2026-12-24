# Archviz Studio MCP — beta

Build dimensioned interior blockouts from Claude Desktop using local Blender and 3ds Max adapters. One stdio MCP server exposes both hosts. Original Python implementation, licensed under Apache-2.0.

## Windows setup

1. Extract this entire repository to a stable location, for example C:\ArchvizStudio. Install Python 3.11 or 3.12 for the MCP process. In PowerShell run:

       cd C:\ArchvizStudio
       py -3.12 -m venv .venv
       .\.venv\Scripts\python.exe -m pip install -r requirements.txt

2. Start one instance of each desired host. In Blender's Python Console run:

       import runpy; runpy.run_path(r"C:\ArchvizStudio\blender_host.py")

   In 3ds Max, use Scripting > Run Script and select max_host.py. The script uses the bundled pymxs and PySide bindings. Run the adapter again after restarting the application. Each host uses the currently open scene. Save a copy before a modelling session.

3. Merge the entry below into the existing mcpServers object in Claude Desktop's developer configuration, substituting your actual absolute paths. Restart Claude Desktop.

       {
         "mcpServers": {
           "archviz-studio": {
             "command": "C:\\ArchvizStudio\\.venv\\Scripts\\python.exe",
             "args": ["C:\\ArchvizStudio\\server.py"]
           }
         }
       }

## Try a kitchen scene

Ask Claude: “Use the blender host. Build a 90 × 60 × 85 cm cabinet called Base01 centred at (0,0,42.5), then add a 94 × 64 × 3 cm countertop called Top01 centred at (0,0,86.5). Give the cabinet sage green and the top ivory. Check world bounds against those dimensions. Correct any mismatch and report the final measurements.” Change the host to max to target 3ds Max.

Tools: inspect_scene lists names, model_object builds an axis-aligned box or 48-sided elliptical cylinder with an RGB material, and check_object reads actual world bounds. For revisions, call model_object with the same owned name and corrected specification. All positions and full dimensions are XYZ in centimetres. Contacts at a shared boundary are valid. Use distinct names for parts. Keep generated objects standalone: rebuilding replaces mesh geometry and the assigned material; in Max it replaces the generated node. Do not animate, rig or link generated parts before rebuilding.

The local bridge uses JSON in the current user's home directory and runs a small polling callback on the DCC main thread. Run client and host as the same OS user; allow one running connector per host. Default stdio has no network listener. Optional HTTP is loopback only. A timeout can mean the host is busy: inspect the scene before retrying.

## Verification and scope

With Blender on PATH and dependencies installed, run python smoke_test.py. It creates a separate factory scene and temporary home, exercises an MCP client and server, and exits Blender afterwards. To validate Max, create the example above in a disposable scene and check Base01 returns minima (-45,-30,0) and maxima (45,30,85). Change width to 100 and confirm bounds ±50 and a single Base01. Confirm an existing unrelated object of the same name is preserved.

Each successful model_object call reads live bounds and compares them with the requested dimensions and centre. A mismatch triggers one rebuild and an independent read-back; persistent mismatches return an error.

## Blender 5.3 beta
On Windows run Test-Blender53.cmd from the extracted folder with Python 3.12 and Blender 5.3 installed. Installs dependencies in .venv and writes demo.png and test-result.txt. Allow the local test dialogs to exercise the temporary factory scene. The test client runs locally. To include EEVEE set TEST_EEVEE=1 first. For production launch the connector from step 2 in a clean separate scene. Remove the default cube manually. Use one client at a time.

For ChatGPT Desktop where local MCP plugins are enabled, use the same stdio command and args as step 3 in a local plugin. For a configured Secure MCP Tunnel run .venv\Scripts\python.exe server.py --http and route the private tunnel to http://127.0.0.1:8000/mcp. Add the tunnel in Plugins > Add custom MCP server where permitted. Never expose the unauthenticated listener publicly. Neither desktop client nor tunnel has been live tested. See https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt

Use the reconstruct prompt or paste this into chat with a reference:
"Study my image and write a detailed English reconstruction prompt. List inferred measurements separately. Use Blender, centimetres and stable names. Confirm layout before build_stage, then detail and lighting, then final output. Inspect before changes. Use estimate_lens with orthogonal vanishing points if available. Return frame_render previews, compare to reference, fix up to three times within approved scope. Report framing, geometry, materials and lighting scores with evidence, target 9/10."

Local reference_image and compare_preview take filenames from %USERPROFILE%\ArchvizAssets. Put only approved images there, including generated texture files. Chat attachments can instead be reviewed directly by the chat model. No automatic image generation, download or paid API. Blender maps use generated box coordinates and object-space normals. frame_render returns PNG stem then preview. Full PNGs and backups remain in ~/.archviz-studio-mcp/blender or max. Review disk use. Open backup manually to undo. Single model_object does not back up. Batch may partially apply. Windows prompts per stage, single edit or image share, not on Linux. Only use trusted local clients. Max rendering uses existing renderer settings and lighting, temporary camera, and basic RGB geometry only. No V-Ray or Corona preset tuning. EEVEE ignores samples here. Scene estimation, visual revisions and scoring depend on the chat model. No autonomous photo-to-mesh solver.

## Test record

![Synthetic cabinet test rendered in Blender](demo.png)

On Windows with Blender 5.3 and Python 3.12, the local MCP test passed object creation, dimension changes, naming conflicts, invalid input, batch modeling, backups, camera setup, Cycles rendering and image comparison. The optional EEVEE step was declined locally. The 3ds Max adapter and desktop client integrations remain unverified.

Run the test in a disposable scene. The bundled Windows launcher assumes Blender is on PATH or installed in its default directory. To test a custom installation, add its directory to PATH and run the smoke test from the virtual environment. The test replaces demo.png.

Keep the bridge directory private. Only use trusted local clients. The default transport is stdio.
