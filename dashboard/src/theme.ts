/** The look each browser remembers. index.html sets it before the page first shows. */
export const THEMES = {
  light: "Light",
  dark: "Dark",
  system: "Same as the computer",
};
export type Theme = keyof typeof THEMES;

const KEY = "undercover-theme";

export function savedTheme() {
  return (localStorage.getItem(KEY) ?? "system") as Theme;
}

export function saveTheme(theme: Theme) {
  localStorage.setItem(KEY, theme);
  document.documentElement.dataset.theme = theme;
}
