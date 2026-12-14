const IMPORTANT = /\s*!important$/;

export default {
  mounted() {
    this.add_classes(this.classes);
    this.add_style(this.style);
    this.add_props(this.props);
  },
  methods: {
    add_classes(classes) {
      document.querySelectorAll(this.selector).forEach((e) => e.classList.add(...classes));
    },
    remove_classes(classes) {
      document.querySelectorAll(this.selector).forEach((e) => e.classList.remove(...classes));
    },
    add_style(style) {
      Object.entries(style).forEach(([key, val]) => {
        // setProperty ignores a value with "!important", so it is passed as the priority instead, like Vue does
        const priority = IMPORTANT.test(val) ? "important" : "";
        const value = val.replace(IMPORTANT, "");
        document.querySelectorAll(this.selector).forEach((e) => e.style.setProperty(key, value, priority));
      });
    },
    remove_style(keys) {
      keys.forEach((key) => document.querySelectorAll(this.selector).forEach((e) => e.style.removeProperty(key)));
    },
    add_props(props) {
      Object.entries(props).forEach(([key, val]) =>
        document.querySelectorAll(this.selector).forEach((e) => e.setAttribute(key, val)),
      );
    },
    remove_props(keys) {
      keys.forEach((key) => document.querySelectorAll(this.selector).forEach((e) => e.removeAttribute(key)));
    },
  },
  props: {
    selector: String,
    classes: Array,
    style: Object,
    props: Object,
  },
};
