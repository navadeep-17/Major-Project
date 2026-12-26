/** Move keyboard focus after React has removed the control that was just used. */
export const focusNext = (find: () => HTMLElement | null | undefined) =>
  requestAnimationFrame(() => find()?.focus());
