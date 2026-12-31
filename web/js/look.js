// The color of the background behind the model.

/** Hue and strength of the color, from 0 to 1; how light it is comes from the settings. */
export const BACKGROUND_HUE = 0.6;
export const BACKGROUND_SATURATION = 0.063;

/** The background of a shade from 0 to 100 as a CSS color. */
export function backgroundColor(shade) {
	return `hsl(${BACKGROUND_HUE * 360} ${BACKGROUND_SATURATION * 100}% ${shade}%)`;
}
