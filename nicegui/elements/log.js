export default {
  template: `<q-scroll-area ref="qRef" @scroll="onScroll"><slot></slot></q-scroll-area>`,
  data() {
    return {
      shouldScroll: true,
      lastHeight: NaN,
    };
  },
  updated() {
    if (this.shouldScroll) {
      this.$nextTick(() =>
        this.$refs.qRef.setScrollPosition("vertical", this.$refs.qRef.getScrollTarget().scrollHeight),
      );
    }
  },
  methods: {
    onScroll(info) {
      if (info.verticalContainerSize === 0 || info.horizontalContainerSize === 0) return;
      if (info.verticalContainerSize !== this.lastHeight) {
        this.lastHeight = info.verticalContainerSize;
        return;
      }
      const { verticalSize, verticalContainerSize, verticalPercentage } = this.$refs.qRef.getScroll();
      const fitsContainer = verticalSize <= verticalContainerSize; // Quasar reports 0% if there is nothing to scroll
      this.shouldScroll = fitsContainer || verticalPercentage === 1.0;
    },
  },
};
