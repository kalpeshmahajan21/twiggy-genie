// The user's place from the browser. Nothing here runs before the user presses "Use my location".
const NO_PLACE = "We could not get your location. Everything still works with the city in your profile.";

// About 100 metres. We round here already, so the exact place never leaves the browser.
const round = (degrees) => Number(degrees.toFixed(3));

export function findPlace(geolocation) {
  return new Promise((resolve, reject) => {
    const failed = () => reject(new Error(NO_PLACE)); // refused, turned off or too slow
    if (!geolocation) return failed();
    geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: round(coords.latitude), lng: round(coords.longitude) }), failed, { timeout: 15000, maximumAge: 60000 });
  });
}

// distance_km is null without a location
export const distanceText = ({ distance_km }) => (distance_km == null ? "" : `, ${distance_km} km away`);
