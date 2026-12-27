const VERSION = 1; // the browser keeps a photo for a year. New photos need a new number

// The photo of a dish. The size in brackets does not matter: "Rasmalai (Large)" uses rasmalai.webp.
// small: 160 pixels, for rows and small cards. tries: how often it failed. Then the address is a little different, so the browser really asks again.
export const photoOf = (dish, { small = false, tries = 0 } = {}) =>
  `/food/${small ? "small/" : ""}${dish.split(" (")[0].trim().toLowerCase().replaceAll(" ", "-")}.webp?v=${VERSION}${tries ? `&try=${tries}` : ""}`;

// How many milliseconds to wait before the next try, or null: give up.
export const retryAfter = (failures) => [1000, 3000][failures] ?? null;

// The small photos of all dishes (270 KB together), loaded while the user is still at the entrance.
export function loadSmallPhotos(dishes) {
  for (const dish of dishes) new Image().src = photoOf(dish, { small: true });
}

export const PHOTO_NOTE = "Photos are AI-made examples. For allergies, trust the dish details, not the photo.";
