// The photo of a dish. The size in brackets does not matter: "Rasmalai (Large)" uses rasmalai.webp.
export const photoOf = (dish) => `/food/${dish.split(" (")[0].trim().toLowerCase().replaceAll(" ", "-")}.webp`;

export const PHOTO_NOTE = "Photos are AI-made examples. For allergies, trust the dish details, not the photo.";
