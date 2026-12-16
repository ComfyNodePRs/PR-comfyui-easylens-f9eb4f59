# Four workflows to try

[Back to the quick start](../README.md)

Open a template or drag its JSON from [example_workflows](../example_workflows) onto ComfyUI. All four have phone sending off. Only the two racing examples need model weights.

| Template | Inputs to copy | First edit |
| --- | --- | --- |
| 01 · Hello Lens | None | Change the text over the person’s head. |
| 02 · Kart sticker | `EL_Kart.png` | Move the sticker from the cheek to the forehead. |
| 03 · Doodle Drift · Candy | `DD_Pop.png`, `DD_Candy.png` | Change the middle bend with **apex**. |
| 04 · Doodle Drift · Neon | `DD_Volt.png`, `DD_Neon.png` | Change the race duration or star count. |

For examples 02–04, copy the listed PNG files from [examples/input](../examples/input) into `ComfyUI/input/` before opening the workflow. You can also upload them with the **Load Image** nodes.

## Use your own sticker

Replace the sample kart with a transparent PNG. **Load Image** sends transparency through its MASK output, so this template has **invert_mask** enabled. If your mask already uses white for the sticker and black for the background, turn that option off.

## Run Doodle Drift

Download both weights and save them under `ComfyUI/models/` in the folders below. Restart ComfyUI after adding them.

| Folder | Download |
| --- | --- |
| `background_removal/` | [birefnet.safetensors](https://huggingface.co/Comfy-Org/BiRefNet/resolve/main/background_removal/birefnet.safetensors) |
| `geometry_estimation/` | [depth_anything_3_small.safetensors](https://huggingface.co/Comfy-Org/Depth-Anything-3/resolve/main/geometry_estimation/depth_anything_3_small.safetensors) |

**SPECS Sketch** draws a stroke from three editable bend values. **Sketch to Track** samples the stroke at 193 points. BiRefNet and Depth Anything 3 help **Kart Mesh** turn the car image into a textured mesh. **Road Paint** uses the sky to color the road. **Doodle Drift** combines those parts into a Snapchat game.

Use a rear view of a car on a simple background for the best cutout. To draw a new course, replace the sketch node with **Load Image** and connect its image to **Sketch to Track**. Use one dark line on white going from bottom to top.

These two workflows run directly in ComfyUI. The separate spatial editor and its relay are optional. The pack builds the Snapchat Lens through Easy Lens. Building a native SPECS project requires Lens Studio.
