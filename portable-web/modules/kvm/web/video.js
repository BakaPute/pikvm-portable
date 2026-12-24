// Vidéo : H.264 décodé par le navigateur, MJPEG en secours.
import {socket} from "./link.js";

export class Video extends EventTarget {
  constructor(canvas, image) {
    super();
    this.canvas = canvas;
    this.image = image;
    this.pen = canvas.getContext("2d", {alpha: false, desynchronized: true});
    this.frames = 0;
    this.width = this.height = 0;
    this.mode = "";
    this.failed = 0;
    image.onload = () => this.size(image.naturalWidth, image.naturalHeight);
    image.onerror = () => {
      if (this.mode === "mjpeg") {
        this.retry = setTimeout(() => this.mjpeg(), 1500);
      }
    };
  }

  start(choice) {
    this.stop();
    this.choice = choice;
    const able = "VideoDecoder" in window;
    if (choice === "mjpeg" || !able || (choice === "auto" && this.failed >= 3)) {
      this.mjpeg();
    } else {
      this.h264();
    }
  }

  stop() {
    this.mode = "";
    clearTimeout(this.retry);
    clearInterval(this.timer);
    if (this.ws) {
      this.ws.onmessage = this.ws.onclose = null;
      this.ws.close();
      this.ws = null;
    }
    this.drop();
    if (this.image.getAttribute("src")) {
      this.image.removeAttribute("src"); // Coupe réellement le flux
    }
  }

  size(width, height) {
    if (width && height && (width !== this.width || height !== this.height)) {
      this.width = width;
      this.height = height;
      this.dispatchEvent(new Event("size"));
    }
  }

  show(mode) {
    this.mode = mode;
    this.canvas.hidden = mode !== "h264";
    this.image.hidden = mode !== "mjpeg";
    this.dispatchEvent(new Event("mode"));
  }

  mjpeg() {
    this.show("mjpeg");
    const blink = Boolean(navigator.userAgentData) || /Chrome\//.test(navigator.userAgent);
    this.image.src = `/streamer/stream?key=${Math.random().toString(36).slice(2)}${blink ? "&advance_headers=1" : "&dual_final_frames=1"}`;
  }

  // --- H.264 ---

  h264() {
    this.show("h264");
    const ws = this.ws = socket("media/ws");
    ws.binaryType = "arraybuffer";
    let missed = 0;
    ws.onopen = () => {
      this.timer = setInterval(() => {
        if (++missed > 6) {
          ws.close();
        } else {
          ws.send(new Uint8Array([0]));
        }
      }, 1000);
    };
    ws.onmessage = ({data}) => {
      if (typeof data === "string") {
        const {event_type: type, event} = JSON.parse(data);
        if (type === "media") {
          const format = event.video?.h264;
          if (!format) {
            this.give("PiKVM ne propose pas de H.264");
            return;
          }
          this.codec = `avc1.${format.profile_level_id}`;
          ws.send(JSON.stringify({event_type: "start", event: {type: "video", format: "h264"}}));
        }
        return;
      }
      const head = new Uint8Array(data, 0, Math.min(2, data.byteLength));
      if (head[0] === 255) {
        missed = 0;
      } else if (head[0] === 1) {
        this.decode(Boolean(head[1]), new Uint8Array(data, 2));
      }
    };
    ws.onclose = () => {
      clearInterval(this.timer);
      this.drop();
      this.ws = null;
      this.retry = setTimeout(() => this.h264(), 1000);
    };
  }

  // Passe en MJPEG, sauf si H.264 est imposé dans les réglages.
  give(reason) {
    this.failed = 3;
    console.warn("KVM:", reason);
    if (this.choice === "auto") {
      this.start("auto");
      this.dispatchEvent(new Event("fallback"));
    }
  }

  drop() {
    if (this.decoder && this.decoder.state !== "closed") {
      this.decoder.close();
    }
    this.decoder = null;
    this.next?.close();
    this.next = null;
  }

  keyframe() {
    if (this.ws?.readyState === 1) {
      this.ws.send(new Uint8Array([1]));
    }
  }

  decode(key, data) {
    if (!this.decoder) {
      if (!key) {
        this.keyframe();
        return;
      }
      const decoder = this.decoder = new VideoDecoder({
        output: (frame) => this.paint(frame),
        error: (error) => {
          if (this.decoder === decoder) {
            this.decoder = null;
            if (++this.failed >= 3) {
              this.give(error.message);
            } else {
              this.keyframe();
            }
          }
        },
      });
      try {
        decoder.configure({codec: this.codec, optimizeForLatency: true});
      } catch (error) {
        this.give(error.message);
        return;
      }
    }
    // Le téléphone ne suit pas : on saute à la prochaine image complète
    // plutôt que d'accumuler du retard.
    if (this.decoder.decodeQueueSize > 6) {
      this.skip = true;
      this.keyframe();
    }
    if (this.skip && !key) {
      return;
    }
    this.skip = false;
    try {
      this.decoder.decode(new EncodedVideoChunk({type: key ? "key" : "delta", timestamp: performance.now() * 1000, data}));
    } catch {
      this.drop();
      this.keyframe();
    }
  }

  paint(frame) {
    if (this.next) { // Toujours la plus récente
      this.next.close();
      this.next = frame;
      return;
    }
    this.next = frame;
    requestAnimationFrame(() => {
      const now = this.next;
      this.next = null;
      if (!now) {
        return;
      }
      if (this.canvas.width !== now.displayWidth || this.canvas.height !== now.displayHeight) {
        this.canvas.width = now.displayWidth;
        this.canvas.height = now.displayHeight;
        this.size(now.displayWidth, now.displayHeight);
      }
      this.pen.drawImage(now, 0, 0);
      now.close();
      this.frames++;
      this.failed = 0;
    });
  }
}
