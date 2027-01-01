export default {
  async mounted() {
    const { Sortable } = await import("nicegui-sortable");
    this.Sortable = Sortable;
    this.bind();
  },
  unmounted() {
    this.sortable?.destroy();
  },
  methods: {
    bind() {
      const element = document.getElementById(this.elementId);
      if (!this.Sortable || !element || element === this.sortable?.el) return;
      this.sortable?.destroy();
      this.sortable = this.Sortable.create(element, {
        ...this.options,
        onEnd: (evt) => {
          const fromId = parseHtmlId(evt.from.id);
          const toId = parseHtmlId(evt.to.id);
          if (isNaN(fromId) || isNaN(toId)) return;
          const fromSlot = mounted_app.elements[fromId]?.slots.default;
          const toSlot = mounted_app.elements[toId]?.slots.default;
          // The HTML element is missing or outside the container for elements like timers, tooltips and menus,
          // but Vue still keeps a placeholder node for them at their position.
          const getNode = (id) => {
            const htmlElement = getHtmlElement(id);
            return evt.to.contains(htmlElement) ? htmlElement : (getElement(id)?.$el ?? getElement(id));
          };
          const itemId = fromSlot?.ids.find((id) => evt.item.contains(getNode(id)));
          if (itemId === undefined || !toSlot) return;
          fromSlot.ids.splice(fromSlot.ids.indexOf(itemId), 1);
          const isBeforeItem = (id) =>
            getNode(id)?.compareDocumentPosition(evt.item) & Node.DOCUMENT_POSITION_FOLLOWING;
          const newSlotIndex = toSlot.ids.filter(isBeforeItem).length;
          toSlot.ids.splice(newSlotIndex, 0, itemId);
          if (fromId !== toId) evt.item.remove(); // Vue re-creates it, but can't always remove the moved node (e.g. ui.input)
          element.dispatchEvent(
            new CustomEvent("sortend", {
              detail: {
                item_id: itemId,
                from_id: fromId,
                to_id: toId,
                old_index: evt.oldIndex,
                new_index: evt.newIndex,
                new_slot_index: newSlotIndex,
              },
              bubbles: false,
            }),
          );
        },
      });
    },
  },
  watch: {
    options: {
      deep: true,
      handler(opts) {
        if (this.sortable) {
          Object.entries(opts).forEach(([k, v]) => this.sortable.option(k, v));
        }
      },
    },
  },
  props: {
    elementId: String,
    options: Object,
  },
};
