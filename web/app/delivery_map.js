import { mapPoints } from "./map_points";

const WIDTH = 280;
const HEIGHT = 170;

// A plain map: only the real coordinates of the restaurant and the user. The rider is simulated, and we say so.
export default function DeliveryMap({ map }) {
  const { restaurant, home, rider } = mapPoints(map, WIDTH, HEIGHT, 30);
  return (
    <figure className="map">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Map with the restaurant, your home and a simulated rider">
        <line x1={restaurant.x} y1={restaurant.y} x2={home.x} y2={home.y} stroke="#17181a" strokeDasharray="4 4" />
        <circle cx={restaurant.x} cy={restaurant.y} r="5" fill="#17181a" />
        <text x={restaurant.x} y={restaurant.y - 12} textAnchor="middle">Restaurant</text>
        <rect x={home.x - 5} y={home.y - 5} width="10" height="10" fill="#17181a" />
        <text x={home.x} y={home.y + 22} textAnchor="middle">You</text>
        <circle cx={rider.x} cy={rider.y} r="8" fill="#ffd91f" stroke="#17181a" strokeWidth="3" />
      </svg>
      <figcaption>The map is simulated. Yellow dot: rider. Not a real delivery.</figcaption>
    </figure>
  );
}
