const { createApp } = Vue;

function formatDetail(detail, fallback) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg || JSON.stringify(item)).join('; ');
  }
  return fallback || '请求失败';
}

createApp({
  data() {
    return {
      durations: [3, 5, 7],
      resolutions: [
        '640x384',
        '768x448',
        '1024x576',
        '384x640',
        '448x768',
        '576x1024',
      ],
      form: {
        prompt: '',
        duration: 5,
        resolution: '768x448',
        seed: -1,
      },
      imageFile: null,
      imagePreview: '',
      formError: '',
      running: false,
      pollTimer: null,
      task: {
        id: null,
        status: 'idle',
        message: '',
        enhanced_prompt: '',
        error: '',
      },
    };
  },
  computed: {
    videoUrl() {
      if (this.task.status !== 'done' || !this.task.id) return '';
      return `api/tasks/${this.task.id}/video`;
    },
    statusClass() {
      return `status-${this.task.status || 'idle'}`;
    },
  },
  beforeUnmount() {
    this.stopPolling();
    if (this.imagePreview) URL.revokeObjectURL(this.imagePreview);
  },
  methods: {
    onImageChange(event) {
      const file = event.target.files[0];
      if (!file) return;
      if (this.imagePreview) URL.revokeObjectURL(this.imagePreview);
      this.imageFile = file;
      this.imagePreview = URL.createObjectURL(file);
    },
    async generate() {
      this.formError = '';
      if (!this.imageFile) {
        this.formError = '请先选择参考图片';
        return;
      }
      if (!this.form.prompt.trim()) {
        this.formError = '请输入中文 Prompt';
        return;
      }

      const seed =
        this.form.seed === '' || this.form.seed === null ? -1 : this.form.seed;

      const data = new FormData();
      data.append('image', this.imageFile);
      data.append('prompt', this.form.prompt);
      data.append('duration', String(this.form.duration));
      data.append('resolution', this.form.resolution);
      data.append('seed', String(seed));

      this.stopPolling();
      this.running = true;
      this.task = {
        id: null,
        status: 'queued',
        message: '正在提交任务...',
        enhanced_prompt: '',
        error: '',
      };

      try {
        const response = await fetch('api/tasks', {
          method: 'POST',
          body: data,
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(formatDetail(payload.detail, response.statusText));
        }
        this.applyTask(payload);
        this.schedulePoll();
      } catch (error) {
        this.task.status = 'failed';
        this.task.message = '提交失败';
        this.task.error = error.message || String(error);
        this.running = false;
      }
    },
    applyTask(payload) {
      this.task = {
        id: payload.id,
        status: payload.status,
        message: payload.message,
        enhanced_prompt: payload.enhanced_prompt || '',
        error: payload.error || '',
      };
    },
    schedulePoll() {
      this.pollTimer = window.setTimeout(() => this.poll(), 1000);
    },
    async poll() {
      if (!this.task.id) return;
      try {
        const response = await fetch(`api/tasks/${this.task.id}`, {
          cache: 'no-store',
        });
        if (!response.ok) throw new Error('任务查询失败');
        const payload = await response.json();
        this.applyTask(payload);
        if (payload.status === 'done' || payload.status === 'failed') {
          this.running = false;
          return;
        }
      } catch (error) {
        this.task.error = error.message || String(error);
      }
      this.schedulePoll();
    },
    stopPolling() {
      if (this.pollTimer) {
        window.clearTimeout(this.pollTimer);
        this.pollTimer = null;
      }
    },
  },
}).mount('#app');
