const openDialogs = new Set();

export default {
  template: `
    <q-dialog @show="addClass" @hide="removeClass">
      <slot />
    </q-dialog>
  `,
  methods: {
    addClass() {
      // prevent the page from scrolling when the dialog is closed (#5031)
      openDialogs.add(this);
      document.documentElement.classList.add("nicegui-dialog-open");
    },
    removeClass() {
      openDialogs.delete(this);
      if (openDialogs.size === 0) {
        document.documentElement.classList.remove("nicegui-dialog-open");
      }
    },
  },
  unmounted() {
    this.removeClass();
  },
};
