export default {
  template: `
    <q-rating ref="qRef" :color="color" v-icon-colors="color">
      <template v-for="(_, name) in $slots" :key="name" v-slot:[name]="slotProps">
        <slot :name="name" v-bind="slotProps || {}" />
      </template>
    </q-rating>
  `,
  props: {
    color: [String, Array],
  },
  directives: {
    iconColors: {
      beforeMount: applyColors, // before the icons are visible, because they would animate a later change
      updated: applyColors,
    },
  },
};

function applyColors(el, { value }) {
  // QRating turns colors into classes like "text-red", which don't exist for CSS colors.
  // So we set the color of the container as well, which the icon inherits if there is no such class.
  const colors = [value].flat();
  el.querySelectorAll(".q-rating__icon-container").forEach((container, i) => {
    container.style.color = ""; // because the browser ignores invalid values like "primary"
    container.style.color = colors[Math.min(i, colors.length - 1)] ?? "";
  });
}
