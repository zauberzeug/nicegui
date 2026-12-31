export default {
  props: {
    requireEscapeHold: Boolean,
  },
  mounted() {
    document.addEventListener("fullscreenchange", this.handleFullscreenChange);
  },
  unmounted() {
    document.removeEventListener("fullscreenchange", this.handleFullscreenChange);
  },
  methods: {
    handleFullscreenChange() {
      this.$emit("update:model-value", Quasar.AppFullscreen.isActive);
    },
    enter() {
      this.pendingRequest = Quasar.AppFullscreen.request().then(() => {
        if (this.requireEscapeHold && navigator.keyboard && typeof navigator.keyboard.lock === "function") {
          navigator.keyboard.lock(["Escape"]);
        }
      }).catch(this.handleFullscreenChange); // e.g. on iPhones, which have no fullscreen
    },
    exit() {
      Promise.resolve(this.pendingRequest).catch(() => {}).then(() => {
        if (document.fullscreenElement) document.exitFullscreen();
      });
    },
  },
};
