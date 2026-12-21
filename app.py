import gradio as gr
from pathlib import Path

from services.llm import optimize_prompt
from services.phosphene import generate_video, wait_for_video


def run_pipeline(image, prompt, duration, resolution, seed):
    width, height = map(int, resolution.split("x"))

    enhanced = optimize_prompt(prompt, duration=int(duration))

    yield enhanced, "正在提交生成任务...", None

    job_id = generate_video(
        image=image,
        prompt=enhanced,
        width=width,
        height=height,
        duration=int(duration),
        seed=int(seed),
    )

    yield enhanced, f"正在生成：{job_id}", None

    video_path = wait_for_video(job_id)

    yield enhanced, "生成完成", video_path


with gr.Blocks(title="Local AI Video Studio") as app:

    gr.Markdown("# Local AI Video Studio")
    gr.Markdown("DeepSeek + Phosphene + Apple MLX")

    with gr.Row():
        with gr.Column():
            image = gr.Image(type="filepath", label="参考图片")

            prompt = gr.Textbox(label="中文 Prompt", lines=5)

            duration = gr.Dropdown(choices=[3, 5, 7], value=5, label="视频时长（秒）")

            resolution = gr.Dropdown(
                choices=[
                    "640x384",
                    "768x448",
                    "1024x576",
                    "384x640",
                    "448x768",
                    "576x1024",
                ],
                value="768x448",
                label="分辨率",
            )

            seed = gr.Number(value=-1, precision=0, label="Seed")

            generate = gr.Button("生成视频", variant="primary")

        with gr.Column():
            enhanced = gr.Textbox(label="DeepSeek 优化后的 Prompt", lines=8)

            status = gr.Textbox(label="任务状态")

            video = gr.Video(label="生成结果")

    generate.click(
        fn=run_pipeline,
        inputs=[image, prompt, duration, resolution, seed],
        outputs=[enhanced, status, video],
        concurrency_limit=1,
    )

app.queue()

phosphene_outputs = (
    Path.home() / "Library" / "Application Support" / "Phosphene" / "outputs"
)

app.launch(
    server_name="192.168.0.20",
    server_port=7860,
    root_path="/video_studio",
    share=False,
    allowed_paths=[str(phosphene_outputs)],
)
