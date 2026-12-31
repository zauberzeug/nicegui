import { leaflet as L } from "nicegui-leaflet";
import { loadResource } from "../../static/utils/resources.js";
import { cleanObject } from "../../static/utils/json.js";

export default {
  template: "<div></div>",
  props: {
    center: Array,
    zoom: Number,
    options: Object,
    drawControl: Object,
    resourcePath: String,
    hideDrawnItems: Boolean,
    additionalResources: Array,
  },
  async mounted() {
    await this.$nextTick(); // wait for window.path_prefix to be set
    await loadResource(window.path_prefix + `${this.resourcePath}/leaflet/leaflet.css`);
    window.L = L;
    await Promise.all(this.additionalResources.map((resource) => loadResource(resource)));
    if (this.drawControl) {
      await Promise.all([
        loadResource(window.path_prefix + `${this.resourcePath}/leaflet-draw/leaflet.draw.css`),
        loadResource(window.path_prefix + `${this.resourcePath}/leaflet-draw/leaflet.draw.js`),
      ]);
    }
    this.map = L.map(this.$el, {
      ...this.options,
      center: this.center,
      zoom: this.zoom,
    });
    for (const type of [
      "baselayerchange",
      "overlayadd",
      "overlayremove",
      "zoomlevelschange",
      "resize",
      "unload",
      "viewreset",
      "load",
      "zoomstart",
      "movestart",
      "zoom",
      "move",
      "zoomend",
      "moveend",
      "popupopen",
      "popupclose",
      "autopanstart",
      "tooltipopen",
      "tooltipclose",
      "locationerror",
      "locationfound",
      "click",
      "dblclick",
      "mousedown",
      "mouseup",
      "mouseover",
      "mouseout",
      "mousemove",
      "contextmenu",
      "keypress",
      "keydown",
      "keyup",
      "preclick",
      "zoomanim",
    ]) {
      this.map.on(type, (e) => {
        this.$emit(`map-${type}`, {
          ...e,
          originalEvent: undefined,
          target: undefined,
          sourceTarget: undefined,
          center: [e.target.getCenter().lat, e.target.getCenter().lng],
          zoom: e.target.getZoom(),
        });
      });
    }
    for (const type of ["layeradd", "layerremove"]) {
      this.map.on(type, (e) => {
        this.$emit(`map-${type}`, {
          id: e.layer.id,
          leaflet_id: e.layer._leaflet_id,
        });
      });
    }
    if (this.drawControl) {
      for (const key in L.Draw.Event) {
        const type = L.Draw.Event[key];
        this.map.on(type, async (e) => {
          await this.$nextTick(); // allow drawn layers to be added
          const cleanedObject = cleanObject(e, [
            "_map",
            "_events",
            "_eventParents",
            "_handlers",
            "_mapToAdd",
            "_initHooksCalled",
          ]);
          this.$emit(type, {
            ...cleanedObject,
            target: undefined,
            sourceTarget: undefined,
          });
        });
      }

      const drawnItems = new L.FeatureGroup();
      this.map.addLayer(drawnItems);

      // Normalize drawControl options: allow boolean True -> {}
      const dc = typeof this.drawControl === "object" ? this.drawControl : {};
      const drawOptions = dc.draw === true ? {} : dc.draw || {};
      let editOptions = dc.edit === true ? {} : dc.edit || {};
      if (typeof editOptions === "object" && "edit" in editOptions) {
        const { edit: _ignoredEditFlag, ...rest } = editOptions;
        editOptions = rest;
      }

      const drawControl = new L.Control.Draw({
        draw: drawOptions,
        edit: {
          ...editOptions,
          featureGroup: drawnItems,
        },
      });
      this.map.addControl(drawControl);
      this.drawnItems = drawnItems;
      this.drawToolbars = Object.values(drawControl._toolbars);
      if (!this.hideDrawnItems) {
        this.map.on("draw:created", (e) => drawnItems.addLayer(e.layer));
      }
    }
    const connectInterval = setInterval(() => {
      if (window.socket.id === undefined) return;
      this.$emit("init");
      clearInterval(connectInterval);
    }, 100);
    this.observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) this.run_map_method("invalidateSize");
    });
    this.observer.observe(this.$el);
  },
  beforeUpdate() {
    this.leafletClasses = [...this.$el.classList].filter((c) => c.startsWith("leaflet-"));
  },
  updated() {
    this.$el.classList.add(...this.leafletClasses); // Vue replaced the root's class attribute
  },
  unmounted() {
    this.observer?.disconnect();
  },
  methods: {
    add_layer(layer, id) {
      let obj = L;
      for (const part of layer.type.split(".")) {
        obj = obj[part];
      }
      const l = obj(...layer.args);
      l.id = id;
      l.addTo(this.map);
    },
    remove_layer(id) {
      this.map.eachLayer((layer) => layer.id === id && this.map.removeLayer(layer));
    },
    clear_layers() {
      // end an active draw, edit or delete mode, because removing its layers would leave the toolbar stuck
      this.drawToolbars?.forEach((toolbar) => toolbar.disable());
      this.drawnItems?.clearLayers();
      // keep the (now empty) group on the map, because it displays the shapes drawn from now on
      this.map.eachLayer((layer) => layer !== this.drawnItems && this.map.removeLayer(layer));
    },
    set_draggable(id, value) {
      this.map.eachLayer((layer) => {
        if (layer.id !== id || !layer.dragging) return;
        layer.options.draggable = value; // in case the marker is removed and added again
        if (value) layer.dragging.enable();
        else layer.dragging.disable();
      });
    },
    run_map_method(name, ...args) {
      if (name.startsWith(":")) {
        name = name.slice(1);
        args = args.map((arg) => new Function(`return (${arg}\n)`)()); // newline ends a comment
      }
      return runMethod(this.map, name, args);
    },
    run_layer_method(id, name, ...args) {
      let result = null;
      this.map.eachLayer((layer) => {
        if (layer.id !== id) return;
        if (name.startsWith(":")) {
          name = name.slice(1);
          args = args.map((arg) => new Function(`return (${arg}\n)`)()); // newline ends a comment
        }
        result = runMethod(layer, name, args);
      });
      return result;
    },
  },
};
