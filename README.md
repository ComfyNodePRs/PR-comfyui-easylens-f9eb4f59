# ComfyUI Easy Lens

**[Comfy Registry](https://registry.comfy.org/publishers/boona13/nodes/easylens)** · [Download v0.1.1 public beta](https://github.com/boona13/comfyui-easylens/releases/download/v0.1.1/comfyui-easylens-0.1.1.zip) · [Four example workflows](example_workflows/) · [Release notes](https://github.com/boona13/comfyui-easylens/releases/tag/v0.1.1)

Build a Snapchat Lens from your ComfyUI workflow and watch the preview in the graph. Start with a line of text. Then try your own image, audio or video.

**Your first Lens needs no model downloads, API key or Lens Studio project.** You’ll need ComfyUI, Node.js and a Snapchat account. This independent project uses [Snap’s Easy Lens CLI](https://docs.lensstudio.com/build-with-ai/easy-lens/getting-started).

![The Hello Lens workflow connects Lens Text to Build Snapchat Lens. The optional Send node is off.](docs/first-lens.png)

## 1. Connect Snapchat

Open a terminal **on the computer that runs ComfyUI**. Install [Node.js LTS](https://nodejs.org/) if you don’t have it. Snap supports Node.js 18 or newer on Apple silicon Macs, Windows x64 and Linux x64.

```sh
npm install -g @snap/easylens-cli@latest
easylens auth login
```

Sign in through the browser. Back in the terminal, run the following command to confirm the connection.

```sh
easylens auth status --check
```

## 2. Install the nodes

**ComfyUI Manager** — Open the custom node manager, search for **Easy Lens for Snapchat** (`easylens` by `@boona13`) and click **Install**. Manager installs the nodes and Python dependencies. You still need to complete the Snapchat setup above.

**Manual install** — If the pack hasn’t appeared in Manager yet, download the [v0.1.1 ZIP](https://github.com/boona13/comfyui-easylens/releases/download/v0.1.1/comfyui-easylens-0.1.1.zip), extract it and move the `comfyui-easylens` folder into `ComfyUI/custom_nodes/`.

Keep only one copy of the pack. Restart ComfyUI, refresh your browser and search for **Build Snapchat Lens** in the node menu. If the node is missing, see [installation help](docs/setup.md).

## 3. Make your first Lens

1. Open **Templates** in ComfyUI and search for **Hello Lens**. You can also drag [01 - Start here - Hello Lens.json](example_workflows/01%20-%20Start%20here%20-%20Hello%20Lens.json) from the extracted folder onto the canvas.
2. In **Lens: Text**, change `HELLO LENS` to your own words. Leave **preview** on and **send** off.
3. Click **Run** once. When Snap finishes, **Build Snapchat Lens** shows a video with your words above the person’s head.

**Want to try it on your phone?** Turn on **send** in **Send to my Snapchat**, run again and open Snapchat with the same account. Turn **send** back off before experimenting. For further edits, click **Open in Easy Lens** on the Build node.

## Use your own work

- **Images** — Connect an image to **Lens: Sticker** or **Lens: Background**. Connect its `lens` output to **Build Snapchat Lens**.
- **Multiple effects** — Connect one part’s `lens` output to the next part’s `lens` input. Build the last part.
- **Games** — Try the [Doodle Drift examples](docs/examples.md) to turn a course, a car and a sky into a head-steered race.

## What goes to Snap?

Running Build sends the recipe and any required media to Snap through your signed-in CLI. Each distinct recipe gets a separate Easy Lens conversation so its editor link stays independent. Turning off **preview** skips the video render. It still builds the Lens. **Send** puts it on your account for phone testing. Public publishing is a separate action. Review imported workflows before running them, especially **send** and **approve_training**.

Use a trusted ComfyUI instance. The pack caches build details, media and rendered previews in `easylens/` under ComfyUI’s user directory. Keep that directory and your CLI credentials private.

[Examples and models](docs/examples.md) · [Setup and troubleshooting](docs/setup.md) · [MIT license](LICENSE)

Community project. Unaffiliated with Snap Inc.
