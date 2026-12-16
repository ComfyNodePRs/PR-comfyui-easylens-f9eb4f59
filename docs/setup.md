# Setup and troubleshooting

[Back to the quick start](../README.md)

## ComfyUI can’t find the nodes

Check that the folder inside `custom_nodes` directly contains `__init__.py`, `nodes.py`, `easylens/` and `web/`. Remove duplicate installations from the active node path. Restart the ComfyUI server, then refresh the browser.

Use a recent ComfyUI installation with Python 3.10 or newer. The release was checked with ComfyUI 0.38.0 and Python 3.12 on macOS. ComfyUI normally includes PyTorch, NumPy, Pillow, SciPy and PyAV. If the startup log reports missing Python packages, install [requirements.txt](../requirements.txt) in the environment ComfyUI uses.

The commands below use Manager’s folder name, `easylens`. For a manual ZIP install, replace it with `comfyui-easylens`.

**Virtual environment** — Activate ComfyUI’s environment and run this from the ComfyUI directory.

```sh
python -m pip install -r custom_nodes/easylens/requirements.txt
```

**Windows portable** — Run this in PowerShell from the directory containing both `python_embeded` and `ComfyUI`.

```powershell
.\python_embeded\python.exe -m pip install -r .\ComfyUI\custom_nodes\easylens\requirements.txt
```

**Desktop** — Use the terminal for the Desktop environment. See [ComfyUI’s installation guide](https://docs.comfy.org/installation/install_custom_node) for the folder layout. If an import mentions `comfy_api.latest`, update ComfyUI before trying again.

## The terminal recognizes Easy Lens but ComfyUI doesn’t

Desktop apps may have a different PATH. Find the launcher on the same computer and under the same user account as the ComfyUI server.

| System | Command |
| --- | --- |
| macOS or Linux | `command -v easylens` |
| Windows PowerShell | `(Get-Command easylens.cmd).Source` |

Create `easylens_config.json` beside the pack’s `__init__.py`. Replace the example value with your actual absolute launcher path. Windows paths can use forward slashes, such as `C:/Users/YourName/AppData/Roaming/npm/easylens.cmd`.

```json
{"easylens_bin": "/opt/homebrew/bin/easylens"}
```

You can also set `EASYLENS_BIN` in the environment that launches ComfyUI. Restart the server after any changes. This setting takes a file path only. Keep credentials out of the file.

## Check the connection

Run `easylens auth status --check` in the terminal. If signed out, run `easylens auth login` again. Avoid posting the full output publicly.

For an optional check of the pack’s CLI discovery and session, run `python check_setup.py` from the pack folder using ComfyUI’s Python. It checks the session through Snap’s CLI without building or sending a Lens.

## Which preview should I save?

For a single variation, the player in **Build Snapchat Lens** and its **preview_video** output use the entire MP4 returned by Snap. Connect **preview_video** to **Save Video** to keep a copy. The separate **preview_frames** image batch and multi-variation comparison grid use the first 180 frames at reduced resolution to limit memory use. For a full video of one variation, build that variation on its own.

## Build finished but I see no preview

- Check that **preview** is on and the preview person is available. Try the sample person in Hello Lens.
- If rendering failed, check the Build node status. Retry with a different preview person. The pack can reuse an existing build.
- For sound, tap and shake interactions, use the optional phone test. A prerecorded preview can’t demonstrate every input.

## Other common issues

| Symptom | What to check |
| --- | --- |
| No Hello Lens template | Drag the JSON from `example_workflows` directly onto the canvas. |
| Missing images or model files | Follow the [example setup](examples.md). Hello Lens requires neither. |
| Old results | Identical recipes can use cached builds. Change the text or another part to create a different recipe. |
| Wrong Snapchat account | Check the account in the CLI, sign in as the intended user and keep separate ComfyUI user directories for different accounts. |
| Working on a remote server | Install and authenticate the CLI on that server. Anyone able to run workflows there may be able to use its signed-in session. |
