// Turns the three places of a delivery map into points of a drawing. North is up, and both directions have the same scale.
export function mapPoints({ restaurant, home, rider }, width, height, margin) {
  const middle = { lat: (restaurant.lat + home.lat) / 2, lng: (restaurant.lng + home.lng) / 2 };
  const narrow = Math.cos((middle.lat * Math.PI) / 180); // a degree of longitude is shorter than one of latitude
  const wide = Math.abs(home.lng - restaurant.lng) * narrow;
  const high = Math.abs(home.lat - restaurant.lat);
  const scale = Math.min((width - 2 * margin) / (wide || 1e-9), (height - 2 * margin) / (high || 1e-9));
  const point = (place) => ({
    x: width / 2 + (place.lng - middle.lng) * narrow * scale,
    y: height / 2 - (place.lat - middle.lat) * scale,
  });
  return { restaurant: point(restaurant), home: point(home), rider: point(rider) };
}
