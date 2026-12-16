import DOMPurify from "dompurify";

// Notes on the styles below:
// - Arrays contain fallbacks: Vue picks the last value supported by the browser.
// - WebKit includes the padding in `height: 100%` of the image when the parent's height comes from its aspect ratio.
//   The combination of `height`, `minHeight` and `maxHeight` works around this.
// - `anchorScope` keeps the overlay and the layers from attaching to another interactive image nested inside this one.
export default {
  template: `
    <div
      :style="{
        position: 'relative',
        aspectRatio: aspectRatio,
        anchorScope: '--nicegui-interactive-image',
      }"
    >
      <img
        ref="img"
        :src="computed_src"
        :style="{
          width: '100%',
          height: ['100%', 'stretch'],
          minHeight: '100%',
          maxHeight: '100%',
          opacity: src ? 1 : 0,
          anchorName: '--nicegui-interactive-image',
        }"
        @load="onImageLoaded"
        v-on="onCrossEvents"
        v-on="onUserEvents"
        draggable="false"
      />
      <svg
        ref="svg"
        :style="{
          position: 'absolute',
          top: ['0', 'anchor(--nicegui-interactive-image top, 0px)'],
          left: ['0', 'anchor(--nicegui-interactive-image left, 0px)'],
          width: ['100%', 'anchor-size(--nicegui-interactive-image width, 100%)'],
          height: ['100%', 'anchor-size(--nicegui-interactive-image height, 100%)'],
          pointerEvents: 'none',
        }"
        :viewBox="viewBox"
        preserveAspectRatio="none"
      >
        <g :style="{ display: showCross ? 'block' : 'none' }">
          <line v-if="cross" :x1="x" y1="0" :x2="x" y2="100%" :stroke="cross === true ? 'black' : cross" />
          <line v-if="cross" x1="0" :y1="y" x2="100%" :y2="y" :stroke="cross === true ? 'black' : cross" />
          <slot name="cross" :x="x" :y="y"></slot>
        </g>
        <g ref="contentGroup"></g>
      </svg>
      <slot></slot>
    </div>
  `,
  data() {
    return {
      viewBox: "0 0 0 0",
      loaded_image_width: 0,
      loaded_image_height: 0,
      x: 100,
      y: 100,
      showCross: false,
      computed_src: undefined,
      waiting_source: undefined,
      loading: false,
      previousContent: null,
    };
  },
  mounted() {
    this.renderContent();
    setTimeout(() => this.compute_src(), 0); // wait for window.path_prefix to be set in app.mounted()
    const handle_completion = () => {
      if (this.waiting_source) {
        this.computed_src = this.waiting_source;
        this.waiting_source = undefined;
      } else {
        this.loading = false;
      }
    };
    this.$refs.img.addEventListener("load", handle_completion);
    this.$refs.img.addEventListener("error", handle_completion);
    for (const event of [
      "pointermove",
      "pointerdown",
      "pointerup",
      "pointerover",
      "pointerout",
      "pointerenter",
      "pointerleave",
      "pointercancel",
    ]) {
      this.$refs.svg.addEventListener(event, (e) => this.onPointerEvent(event, e));
    }
  },
  updated() {
    this.renderContent();
    this.compute_src();
  },
  methods: {
    renderContent() {
      const content = this.content || "";
      if (content === this.previousContent) return;
      if (this.sanitize) {
        const sanitized = DOMPurify.sanitize(`<svg>${content}</svg>`, {
          USE_PROFILES: { svg: true, svgFilters: true },
        });
        const match = sanitized.match(/^<svg>(.*)<\/svg>$/is);
        this.$refs.contentGroup.innerHTML = match ? match[1] : "";
      } else {
        this.$refs.contentGroup.innerHTML = content;
      }
      this.previousContent = content;
    },
    compute_src() {
      const suffix = this.t ? (this.src.includes("?") ? "&" : "?") + "_nicegui_t=" + this.t : "";
      const new_src = (this.src.startsWith("/") ? window.path_prefix : "") + this.src + suffix;
      if (new_src == this.computed_src) {
        return;
      }
      if (this.loading) {
        this.waiting_source = new_src;
      } else {
        this.computed_src = new_src;
        this.loading = true;
      }
      if (!this.src && this.size) {
        this.updateViewbox(this.size[0], this.size[1]);
      }
    },
    refreshImageDimensions() {
      // Re-sync cached dimensions with the live <img> when the stream changed size without firing "load" (#6122).
      // No event fires for an in-place naturalWidth change, so this only catches up on the next interaction.
      const img = this.$refs.img;
      if (
        this.src &&
        img.naturalWidth &&
        img.naturalHeight &&
        (img.naturalWidth !== this.loaded_image_width || img.naturalHeight !== this.loaded_image_height)
      ) {
        this.storeImageDimensions(img);
      }
    },
    imageSize() {
      this.refreshImageDimensions();
      if (this.src) return [this.loaded_image_width, this.loaded_image_height];
      return this.size || [1, 1];
    },
    updateCrossHair(e) {
      const [width, height] = this.imageSize();
      this.x = (e.offsetX * width) / e.target.clientWidth;
      this.y = (e.offsetY * height) / e.target.clientHeight;
    },
    onImageLoaded(e) {
      this.storeImageDimensions(e.target);
    },
    storeImageDimensions(img) {
      this.loaded_image_width = img.naturalWidth;
      this.loaded_image_height = img.naturalHeight;
      this.updateViewbox(this.loaded_image_width, this.loaded_image_height);
      this.$emit("loaded", { width: this.loaded_image_width, height: this.loaded_image_height, source: img.src });
    },
    onMouseEvent(type, e) {
      const [imageWidth, imageHeight] = this.imageSize();
      this.$emit("mouse", {
        mouse_event_type: type,
        image_x: (e.offsetX * imageWidth) / this.$refs.img.clientWidth,
        image_y: (e.offsetY * imageHeight) / this.$refs.img.clientHeight,
        button: e.button,
        buttons: e.buttons,
        altKey: e.altKey,
        ctrlKey: e.ctrlKey,
        metaKey: e.metaKey,
        shiftKey: e.shiftKey,
      });
    },
    onPointerEvent(type, e) {
      const [imageWidth, imageHeight] = this.imageSize();
      this.$emit(`svg:${type}`, {
        type: type,
        element_id: e.target.id,
        image_x: (e.offsetX * imageWidth) / this.$refs.svg.clientWidth,
        image_y: (e.offsetY * imageHeight) / this.$refs.svg.clientHeight,
      });
    },
    updateViewbox(width, height) {
      this.viewBox = `0 0 ${width} ${height}`;
    },
  },
  computed: {
    aspectRatio() {
      // "auto" makes the ratio refer to the content box, so padding on the outer element is excluded (#6608)
      if (this.size) return `auto ${this.size[0]} / ${this.size[1]}`;
      if (this.loaded_image_width && this.loaded_image_height) {
        return `auto ${this.loaded_image_width} / ${this.loaded_image_height}`;
      }
      return undefined;
    },
    onCrossEvents() {
      if (!this.cross && !this.$slots.cross) return {};
      return {
        mouseenter: () => (this.showCross = true),
        mouseleave: () => (this.showCross = false),
        mousemove: (event) => this.updateCrossHair(event),
      };
    },
    onUserEvents() {
      const events = {};
      for (const type of this.events || []) {
        events[type] = (event) => this.onMouseEvent(type, event);
      }
      return events;
    },
  },
  props: {
    src: String,
    content: String,
    size: Object,
    events: Array,
    cross: Boolean,
    t: String,
    sanitize: Boolean,
  },
};
