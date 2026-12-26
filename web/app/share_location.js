import { call } from "./api";
import { findPlace } from "./location";

// Asks the browser for the place and sends it, rounded. Returns {delivers, city, message}.
export const shareLocation = async () => call("/api/me/location", "PUT", await findPlace(navigator.geolocation));
