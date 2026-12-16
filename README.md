# ComfyUI Easy Lens

Build and preview Snapchat Lenses in ComfyUI with 37 custom nodes and [four example workflows](docs/examples.md). Start with floating text or turn a sketch into a head-steered racing game.

**[Comfy Registry](https://registry.comfy.org/publishers/boona13/nodes/easylens)** · [Example workflows](example_workflows/) · [v0.1.1 public beta](https://github.com/boona13/comfyui-easylens/releases/tag/v0.1.1)

## 1. Install from ComfyUI Manager

1. In ComfyUI, open **Manager → Custom Nodes Manager**.
2. Search for **Easy Lens for Snapchat** (`easylens` by `@boona13`).
3. Click **Install**. Choose **0.1.1** if listed. If Manager only offers **Nightly**, that installs the latest code from GitHub.
4. Restart ComfyUI and refresh your browser. Search for **Build Snapchat Lens** in the node menu to check the installation.

Manager installs the nodes and their Python dependencies. **You still need to connect Snapchat once** on the computer running ComfyUI.

<details>
<summary>Already installed manually, or can't find the pack?</summary>

Keep only one copy. If you already installed the ZIP, you can skip to step 2. To switch to Manager, move the manual copy out of `ComfyUI/custom_nodes/` first. Keep any local configuration.

If Manager doesn't list the pack, download the [v0.1.1 ZIP](https://github.com/boona13/comfyui-easylens/releases/download/v0.1.1/comfyui-easylens-0.1.1.zip), extract it and move the `comfyui-easylens` folder into `ComfyUI/custom_nodes/`. Restart ComfyUI and refresh your browser. See [installation help](docs/setup.md) if the nodes are missing.

</details>

## 2. Connect Snapchat

Install [Node.js LTS](https://nodejs.org/). Open a terminal on the computer running ComfyUI and install [Snap’s Easy Lens CLI](https://docs.lensstudio.com/build-with-ai/easy-lens/getting-started).

```sh
npm install -g @snap/easylens-cli@latest
easylens auth login
```

Sign in through the browser. Back in the terminal, run the following command to confirm the connection.

```sh
easylens auth status --check
```

If you just installed Node.js, restart ComfyUI so it can find the CLI. See [setup help](docs/setup.md) if the CLI works in your terminal but ComfyUI can’t find it.

## 3. Make your first Lens

**Hello Lens** needs no model downloads, API key or Lens Studio project.

![The Hello Lens workflow connects Lens Text to Build Snapchat Lens. The optional Send node is off.](docs/first-lens.png)

1. Open **Templates** in ComfyUI and search for **Hello Lens**. You can also download [the workflow JSON](example_workflows/01%20-%20Start%20here%20-%20Hello%20Lens.json) and drag it onto the canvas.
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
