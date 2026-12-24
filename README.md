# Archviz Studio MCP · beta

Local Blender 5.3 stdio connector. 52 typed tools, 19 initially visible. Tests use Blender 5.3.1 and Python 3.12. Back up your work before using this beta. The connector is for one trusted local client and one Blender process at a time.

## Start on Windows
1. Extract the project into a writable folder. In PowerShell there, run the following.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Start-Blender.cmd
```

If the Python launcher is unavailable, use the full path to Python 3.12. In an existing Blender session you can instead open blender_host.py in the Scripting workspace and run it once. Avoid running two hosts on the same bridge. Backups, tokens and cached downloads stay under runtime. A fresh Blender restart needs a fresh connector start.

2. Configure a local stdio MCP client. Replace both paths below. Keep the same project directory as the Blender script.

```json
{"mcpServers":{"archviz":{"command":"C:/Studio/.venv/Scripts/python.exe","args":["C:/Studio/server.py"]}}}
```

3. Call inspect_scene and load_category with category all, then refresh tools. Individual categories are architecture, mesh, materials, assets, render and motion. This is a local server. A cloud client requires a separately secured compatible bridge. No public HTTP endpoint is included. Client integrations have not been verified with ChatGPT or Claude.

## Reference workflow
Place an image under References and call inspect_reference with its filename or pass raw base64 through image_base64. No arbitrary filesystem reads. A client must pass the image bytes or filename explicitly. Use build_reference with the chosen kind and measured dimensions. This creates a separate scene. Use audit_scene without rendering. See [the detailed study guide](REFERENCE.md). For a catalogue model set filename to web, kind to model, query to sofa and height_cm to 90. With an actual local filename and online true the adapter also compares catalogue thumbnails. Only the search term goes to the catalogue. Render calls are optional.

The local template samples a palette and uses prescribed geometry. A character is a clothed rigid-weight mannequin. Hidden geometry, comfort, identity and precise photo matching are unverified. Use separate authored models when fidelity matters.

## Assets
Poly Haven supplies 1K materials, HDRIs and compatible glTF models. ambientCG supplies 1K material archives. Sketchfab, BlenderKit and Poly Pizza offer search or catalogue information only. Use their approved downloads and verify licence terms. Other manual links are in search_assets. Reviewed local assets belong in runtime/assets/local/NAME with asset.json and a self-contained GLB or maps named Color, NormalGL, Roughness, Metallic and Displacement. An example metadata record follows.

```json
{"source":"local","id":"NAME","licence":"owned","author":"Creator","url":"local","kind":"model"}
```

Automatic application accepts owned, CC0 and CC-BY with metadata. Preserve author attribution. The licence report covers tagged assets and flags untagged image materials for review. The report cannot establish rights for arbitrary existing scenes. Network requests on the Blender thread may pause the UI during downloads.

## Checks
Run python -m unittest from the environment. Set BLENDER to the full executable path on other installations. STUDIO_CORE_ONLY=1 skips the Blender subprocess. Default tests produce no renders. STUDIO_RENDER=1 opts into the render path. Historical scores apply only to the earlier internal fixtures. No demo photos or proof renders are bundled. The default demo input is an in-memory colour sample. Pass an actual filename for photo analysis. Original project history is preserved on the main branch.

