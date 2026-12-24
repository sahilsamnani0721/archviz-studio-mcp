# Archviz Studio MCP — beta

Build dimensioned interior blockouts from Claude Desktop using a local Blender adapter. One stdio MCP server exposes Blender capabilities. Archviz code uses Apache-2.0. Selected third-party Python modules are included with MIT licenses in [THIRD_PARTY.md](THIRD_PARTY.md).

## Reference workflows

![Bedroom blockout rendered in Blender](Bedroom-Demo.png)

This upgrade exposes 286 MCP tools. The Blender adapter uses 29 selected operations from Blender MCP Pro plus generated domain capabilities for scene, objects, mesh, booleans, modifiers, architecture, materials, UV, geometry nodes, lighting, cameras, animation, rigging, sculpting, curves, physics, rendering, compositing, sequencer, file I/O, assets and workflow. The included studio_sources.zip contains plain Python source for the two MIT integrations. Leave it next to server.py and blender_host.py. No separate network listener is needed.

## Architecture and security

- The centralized `registry.py` maps every tool to perception, declarative, imperative or controlled-fallback layers.
- Every tool returns `{ok, data, warnings, error}`. Image tools return the envelope as text plus the image content.
- `security.py` creates a per-user 256-bit token, signs commands and replies with HMAC-SHA256, validates timestamps, and rejects replayed sequences.
- `execution.py` provides a thread-safe, render-aware queue. Blender executes queued work on its application main thread.
- `create_checkpoint`, `restore_checkpoint`, `undo_last`, and `list_checkpoints` provide named Blender recovery points.
- The 264 generated domain tools route through `domain_dispatch.py` and execute specialized Blender operations for scene, mesh, architecture, materials, UV, nodes, lighting, cameras, animation, rigging, physics, render, compositor, sequencer, files, assets and workflow.

- **Bedroom** — bedroom_scene creates an editable front-facing blockout from bed width in centimeters, wall and fabric linear RGB, and focal length. The sample uses a 180 cm bed. No automatic bedroom photo reconstruction.
- **TV room** — put a frontal TV wall photo in References and call analyze_reference then auto_tv_room. The fitter detects a dark rectangle and adapts a bundled layout. It compares small Cycles previews by RGB difference. It cannot infer hidden geometry. Optional screen_width_cm sets scale. On Windows, photo_picker.py opens a file picker and can resume interrupted previews for the same image. Set ARCHVIZ_BLENDER to the Blender executable or add Blender to PATH. Use only one live adapter per bridge.
- **Custom scenes** — reference_scene accepts a JSON plan with dimensions in metres and rotations in radians. Inspect living.json for an example. Builds a new scene and saves a copy of the whole project, so use a fresh project. Photo analysis and previews may return images to the requesting chat after confirmation.
- **Detailed edits** — studio_catalog lists operation signatures. studio_batch accepts 1–40 operations in Blender units. Use named meshes, UV unwrap, modifiers, lights and cameras. Backups precede edits, but failures can leave partial changes.

## Materials and lighting

Use studio_assets with a short query, a kind (material, model or hdri) and optional source. Searches contact the selected providers. Use studio_surface with the source and ID for a 1K material on an existing UV-mapped Principled material or an HDRI. Downloaded images stay in References. Pack external files before sharing a scene.

| Provider | Integration |
| --- | --- |
| [Poly Haven](https://polyhaven.com/) | Search plus CC0 PBR maps and HDRI |
| [ambientCG](https://ambientcg.com/) | Search plus compatible 1K CC0 archives |
| [BlenderKit](https://www.blenderkit.com/) | Free search results only. Review the license on each asset. |
| [Sketchfab](https://sketchfab.com/) | Search downloadable models; set `SKETCHFAB_API_TOKEN` for downloads. License is stored with each asset. |
| [Hyper3D Rodin](https://hyper3d.ai/) | Image-to-3D generation; set `RODIN_API_KEY`. Paid credits require explicit approval. |
| [Poly Pizza](https://poly.pizza/) | Search and download GLB models; attribution metadata is stored locally. |
| [Fab](https://www.fab.com/) | Account-specific API integration; set `FAB_API_URL` and `FAB_API_TOKEN`. |
| Local library | Search `~/ArchvizAssets` and repository `References`; no network access. |
| [cgbookcase](https://www.cgbookcase.com/textures/), [ShareTextures](https://www.sharetextures.com/), [TextureCan](https://www.texturecan.com/) | Manual download. Put authorized PNG or JPEG maps in References and use add_image_texture via studio_batch. |

texture_sources lists these sites. No automatic mesh downloads. No downloaded code is executed by the asset workflow.

## Windows setup

1. Extract this entire repository to a stable location, for example C:\ArchvizStudio. Install Python 3.11 or 3.12 for the MCP process. In PowerShell run:

       cd C:\ArchvizStudio
       py -3.12 -m venv .venv
       .\.venv\Scripts\python.exe -m pip install -r requirements.txt

2. Start Blender and run this in Blender's Python Console:

       import runpy; runpy.run_path(r"C:\ArchvizStudio\blender_host.py")

   Run the adapter again after restarting Blender. The adapter uses the currently open scene. Save a copy before a modelling session.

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

Ask Claude: “Use Blender. Build a 90 × 60 × 85 cm cabinet called Base01 centred at (0,0,42.5), then add a 94 × 64 × 3 cm countertop called Top01 centred at (0,0,86.5). Give the cabinet sage green and the top ivory. Check world bounds against those dimensions. Correct any mismatch and report the final measurements.”

Tools: inspect_scene lists names, model_object builds an axis-aligned box or 48-sided elliptical cylinder with an RGB material, and check_object reads actual world bounds. For revisions, call model_object with the same owned name and corrected specification. All positions and full dimensions are XYZ in centimetres. Contacts at a shared boundary are valid. Use distinct names for parts. Keep generated objects standalone: rebuilding replaces mesh geometry and the assigned material. Do not animate, rig or link generated parts before rebuilding.

The local bridge uses signed JSON in the current user's home directory and runs a small polling callback on the DCC main thread. A host start rotates the per-user token. Run client and host as the same OS user; allow one running connector per host. Default stdio has no network listener. Optional HTTP is loopback only. A timeout can mean the host is busy: inspect the scene before retrying.

## Verification and scope

With Blender on PATH and dependencies installed, run python smoke_test.py. It creates a separate factory scene and temporary home, exercises an MCP client and server, and exits Blender afterwards.

Each successful model_object call reads live bounds and compares them with the requested dimensions and centre. A mismatch triggers one rebuild and an independent read-back; persistent mismatches return an error.

Run `python -m unittest -v test_architecture.py` for architecture, HMAC replay/tamper, authenticated bridge, execution queue, crash recovery, concurrency, generated-tool registration, domain dispatch and stdio MCP integration tests.

Run `python -m unittest -v test_blender_domains.py` for live specialized domain operations in Blender. Run `python -m unittest -v test_reference_pipeline.py` for live reference analysis, render comparison and iterative correction.

## Blender 5.3 beta
On Windows run Test-Blender53.cmd from the extracted folder with Python 3.12 and Blender 5.3 installed. Installs dependencies in .venv and writes demo.png and test-result.txt. Allow the local test dialogs to exercise the temporary factory scene. The test client runs locally. To include EEVEE set TEST_EEVEE=1 first. For production launch the connector from step 2 in a clean separate scene. Remove the default cube manually. Use one client at a time.

For ChatGPT Desktop where local MCP plugins are enabled, use the same stdio command and args as step 3 in a local plugin. For a configured Secure MCP Tunnel run .venv\Scripts\python.exe server.py --http and route the private tunnel to http://127.0.0.1:8000/mcp. Add the tunnel in Plugins > Add custom MCP server where permitted. Never expose the unauthenticated listener publicly. Neither desktop client nor tunnel has been live tested. See https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt

Use the reconstruct prompt or paste this into chat with a reference:
"Study my image and write a detailed English reconstruction prompt. List inferred measurements separately. Use Blender, centimetres and stable names. Confirm layout before build_stage, then detail and lighting, then final output. Inspect before changes. Use estimate_lens with orthogonal vanishing points if available. Return frame_render previews, compare to reference, fix up to three times within approved scope. Report framing, geometry, materials and lighting scores with evidence, target 9/10."

Local reference_image and compare_preview take filenames from %USERPROFILE%\ArchvizAssets. Put only approved images there, including generated texture files. Chat attachments can instead be reviewed directly by the chat model. No automatic image generation, download or paid API. Blender maps use generated box coordinates and object-space normals. frame_render returns PNG stem then preview. Full PNGs and backups remain in ~/.archviz-studio-mcp/blender. Review disk use. Open backup manually to undo. Single model_object does not back up. Batch may partially apply. Windows prompts per stage, single edit or image share, not on Linux. Only use trusted local clients. EEVEE ignores samples here. Scene estimation, visual revisions and scoring depend on the chat model. No autonomous photo-to-mesh solver.

## Test record

![Synthetic cabinet test rendered in Blender](demo.png)

On Windows with Blender 5.3 and Python 3.12, the local MCP test passed object creation, dimension changes, naming conflicts, invalid input, batch modeling, backups, camera setup, Cycles rendering and image comparison. The optional EEVEE step was declined locally.

The architecture test suite currently passes all eight tests. It verifies 286-tool discovery, structured responses, HMAC authentication and replay rejection, authenticated bridge round trips, queue execution, crash recovery, concurrent render queue behavior, generated capability routing and Blender domain dispatch.

Live specialized domain tests pass on Blender 5.3.1 and Blender 4.5.5. The live suite creates and edits mesh, boolean, modifier, architectural, material, UV, geometry-node, lighting, camera, animation, rigging, sculpt, curve, physics, render, compositor, sequencer, file, asset and workflow data.

Live reference reconstruction tests pass on Blender 5.3.1 and 4.5.5. A one-pass Bedroom-Demo comparison measured 73.85% similarity on Blender 5.3.1 and 74.15% on Blender 4.5.5 using RMSE-based similarity. The report also records RMSE, mean absolute difference and edge RMSE. These are measured comparisons, not unsupported visual-quality claims.

Run the test in a disposable scene. The bundled Windows launcher assumes Blender is on PATH or installed in its default directory. To test a custom installation, add its directory to PATH and run the smoke test from the virtual environment. The test replaces demo.png.

Keep the bridge directory private. Only use trusted local clients. The default transport is stdio.
