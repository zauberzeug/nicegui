import { echarts, loadEchartsGL } from "nicegui-echart";
import { convertDynamicProperties } from "../../static/utils/dynamic_properties.js";

// Options whose content comes from data: lists of items and dictionaries keyed by data names.
// Derived from the ECharts option types (types/dist/shared.d.ts); recheck when updating ECharts.
const DATA_KEYS = new Set([
  "data",
  "source",
  "nodes",
  "links",
  "edges",
  "categories",
  "indicator",
  "regions",
  "nameMap",
  "selected",
  "selectedMap",
  "geoCoord",
]);

export default {
  template: "<div></div>",
  async mounted() {
    await new Promise((resolve) => setTimeout(resolve, 0)); // wait for Tailwind classes to be applied
    if (this.enable3d) {
      await loadEchartsGL();
    }

    const theme_name = this.theme ? createRandomUUID() : null;
    try {
      if (typeof this.theme == "string") {
        const response = await fetch(this.theme);
        echarts.registerTheme(theme_name, await response.json());
      } else if (this.theme) {
        echarts.registerTheme(theme_name, this.theme);
      }
    } catch (error) {
      console.error("Could not register theme:", error);
    }
    if (this.unmounted) return; // unmounted while awaiting, so there is nothing to draw on anymore

    this.chart = echarts.init(this.$el, theme_name, { renderer: this.renderer });
    this.chart.on("click", (e) => this.$emit("componentClick", e));
    for (const event of [
      "click",
      "dblclick",
      "mousedown",
      "mousemove",
      "mouseup",
      "mouseover",
      "mouseout",
      "globalout",
      "contextmenu",
      "highlight",
      "downplay",
      "selectchanged",
      "legendselectchanged",
      "legendselected",
      "legendunselected",
      "legendselectall",
      "legendinverseselect",
      "legendscroll",
      "datazoom",
      "datarangeselected",
      "graphroam",
      "georoam",
      "treeroam",
      "timelinechanged",
      "timelineplaychanged",
      "restore",
      "dataviewchanged",
      "magictypechanged",
      "geoselectchanged",
      "geoselected",
      "geounselected",
      "axisareaselected",
      "brush",
      "brushEnd",
      "brushselected",
      "globalcursortaken",
      "rendered",
      "finished",
    ]) {
      this.chart.on(event, (e) => this.$emit(`chart:${event}`, e));
    }

    let initialResizeTriggered = false;
    const initialWidth = this.$el.offsetWidth;
    const initialHeight = this.$el.offsetHeight;
    this.resizeObserver = new ResizeObserver(() => {
      if (!initialResizeTriggered) {
        initialResizeTriggered = true;
        if (this.$el.offsetWidth === initialWidth && this.$el.offsetHeight === initialHeight) {
          return;
        }
      }
      this.chart.resize();
    });
    this.resizeObserver.observe(this.$el);

    this.update_chart();
  },
  beforeUnmount() {
    this.unmounted = true; // may run before the async mounted() has created the chart
    this.chart?.dispose();
  },
  unmounted() {
    this.resizeObserver?.disconnect();
  },
  methods: {
    update_chart() {
      if (!this.chart) {
        if (!this.unmounted) setTimeout(this.update_chart, 10); // the chart is still being created
        return;
      }
      convertDynamicProperties(this.options, true, DATA_KEYS);
      this.chart.setOption(this.options, {
        notMerge: this.chart.getOption()?.series?.length != this.options.series?.length,
      });
    },
    run_chart_method(name, ...args) {
      if (name.startsWith(":")) {
        name = name.slice(1);
        args = args.map((arg) => new Function(`return (${arg}\n)`)()); // newline ends a comment
      }
      return runMethod(this.chart, name, args);
    },
  },
  props: {
    options: Object,
    enable3d: Boolean,
    renderer: String,
    theme: String,
  },
};
