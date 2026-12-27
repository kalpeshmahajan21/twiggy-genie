// Line drawings, made in code: the fields, the diets and allergies, a landmark for each city, and the food in the background.
const lines = (size, box, width, drawing) => (
  <svg width={size} height={size} viewBox={`0 0 ${box} ${box}`} fill="none" stroke="currentColor" strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{drawing}</svg>
);

// ---------- Fields and headings ----------

const FIELD = {
  mail: <><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M4 7.5l8 6 8-6"/></>,
  lock: <><rect x="5" y="11" width="14" height="9" rx="2.5"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></>,
  eye: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/></>,
  house: <path d="M4 11l8-7 8 7v9h-5v-5H9v5H4z"/>,
  map: <path d="M3.5 6.5l5.5-2 6 2 5.5-2v13l-5.5 2-6-2-5.5 2zM9 4.5v13M15 6.5v13"/>,
  num: <path d="M9 4L7 20M17 4l-2 16M4 9h16M3.5 15h16"/>,
  pin: <><path d="M12 21c4-4.5 7-7.7 7-11.5a7 7 0 0 0-14 0C5 13.3 8 16.5 12 21z"/><circle cx="12" cy="9.5" r="2.5"/></>,
  person: <><circle cx="12" cy="8" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/></>,
  heart: <path d="M12 20C5 15 3.5 11.5 3.5 9A4.4 4.4 0 0 1 12 7.5 4.4 4.4 0 0 1 20.5 9c0 2.5-1.5 6-8.5 11z"/>,
  wallet: <><rect x="3" y="6" width="18" height="13" rx="3"/><path d="M15 12.5h6M6 6l9-3 1.5 3"/></>,
  rs: <path d="M7 5h10M7 9h10M7 5h3.5a4 4 0 0 1 0 8H7l7 7"/>,
  book: <path d="M12 6c-2-1.5-5-1.5-8-1v13c3-.5 6-.5 8 1 2-1.5 5-1.5 8-1V5c-3-.5-6-.5-8 1zM12 6v13"/>,
  food: <path d="M7 3v7a2.5 2.5 0 0 0 2.5 0M4.5 3v5a2.5 2.5 0 0 0 5 0V3M7 10v11M17 21v-7h-3c0-6 1-10 3-11z"/>,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></>,
  out: <path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9"/>,
};
export const FieldIcon = ({ name }) => lines(22, 24, 1.8, FIELD[name]);

// ---------- Diets and allergies ----------

const CHOICES = {
  veg: <path d="M5 19C4 10 9 4.5 20 4c.5 10-5 15.5-13 14M5 20c2-5 5-8 9-10"/>,
  jain: <path d="M12 21v-9M12 13C12 8.5 9 6 4 6c0 4.5 3 7 8 7zM12 11c0-4 2.5-7 8-7 0 5-3 7-8 7z"/>,
  eggetarian: <><path d="M12 3c3.5 0 6.5 5.5 6.5 10.5a6.5 6.5 0 0 1-13 0C5.5 8.5 8.5 3 12 3z"/><path d="M8.5 13.5A3.5 3.5 0 0 0 12 17"/></>,
  nonveg: <path d="M13.5 14.5C9 15 7.5 11.5 9 8c1.5-3.5 5-5.5 8-4.5 3.5 1 4.5 5 2.5 8-1.5 2.3-3.5 2.8-6 3zM10.5 13.5L6.5 17.5c-1-.7-2.5.2-2.5 1.5 0 1 .8 1.5 1.5 1.5 0 .8.7 1.5 1.7 1.5 1.3 0 2-1.5 1.3-2.5l3.5-4"/>,
  dairy: <path d="M9 3h6v3l2 3.5V20a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 7 20V9.5L9 6zM9 6h6M7 13c2-1.2 3.5 1.2 5 0s3-1.2 5 0"/>,
  egg: <><path d="M12 3c3.5 0 6.5 5.5 6.5 10.5a6.5 6.5 0 0 1-13 0C5.5 8.5 8.5 3 12 3z"/><path d="M8.5 13.5A3.5 3.5 0 0 0 12 17"/></>,
  fish: <><path d="M3 12c3-5 9-6.5 14-1.5L21 7v10l-4-3.5C12 18.5 6 17 3 12z"/><path d="M7.5 11h.01M11 9c1 2 1 4 0 6"/></>,
  gluten: <path d="M12 21V7M12 7c-2-1.5-2-3 0-5 2 2 2 3.5 0 5zM12 12c-3.5 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 12c3.5 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4zM12 17c-3.5 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 17c3.5 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4z"/>,
  peanut: <><path d="M12 2.5c3 0 4.5 2 4.5 4.5 0 1.8-1 2.8-1 4.5s1.8 2.8 1.8 5.2c0 2.8-2.3 4.8-5.3 4.8s-5.3-2-5.3-4.8c0-2.4 1.8-3.5 1.8-5.2s-1-2.7-1-4.5c0-2.5 1.5-4.5 4.5-4.5z"/><path d="M11 6.5h.01M13.5 8.5h.01M10 15h.01M13.5 14h.01M12 18h.01"/></>,
  shellfish: <path d="M12 20C6 18 3 14 3.5 9 6 5.5 9 4 12 4s6 1.5 8.5 5c.5 5-2.5 9-8.5 11zM12 20V4M12 20L7 6M12 20l5-14M9.5 20.5h5"/>,
  soy: <><path d="M4 17C4 9 9 4 19 4c1.5 9-4 15-12 15.5C5.5 19.5 4 18.5 4 17zM19 4l2-1.5"/><circle cx="9" cy="15" r="1.8"/><circle cx="12.5" cy="11.5" r="1.8"/><circle cx="15.8" cy="8" r="1.5"/></>,
  tree_nut: <path d="M5 9.5C5 6.5 8 5 12 5s7 1.5 7 4.5zM12 5V2.5M6 9.5c0 6 2.5 9.5 6 12 3.5-2.5 6-6 6-12"/>,
};
// Nothing for an allergy that we do not know
export const ChoiceIcon = ({ name }) => CHOICES[name] ? lines(26, 24, 1.8, CHOICES[name]) : null;

// ---------- Cities ----------

const LANDMARKS = {
  Bengaluru: <path d="M5 41h38M9 41V25h30v16M14 41V29M20 41V29M28 41V29M34 41V29M17 25v-5h14v5M19 20c0-6 10-6 10 0M24 15.5V10M9 25l2-4h2l2 4M33 25l2-4h2l2 4"/>,
  Chennai: <path d="M8 41h32M12 41l2-8h20l2 8M14 33l2-7h16l2 7M16 26l2-7h12l2 7M18 19l2-6h8l2 6M20 13c0-4 8-4 8 0M24 10V6M21 41v-5h6v5"/>,
  Delhi: <path d="M7 41h34M12 41V17h24v24M12 21h24M14 17v-4h20v4M17 13v-3h14v3M18 41V30c0-7 12-7 12 0v11"/>,
  Hyderabad: <path d="M6 41h36M11 41V12M15 41V12M33 41V12M37 41V12M15 22h18M15 27h18M10 12c0-5 6-5 6 0zM32 12c0-5 6-5 6 0zM13 8V5M35 8V5M19 41v-5c0-6 10-6 10 0v5M20 22v-4h8v4"/>,
  Mumbai: <path d="M5 41h38M9 41V22h30v19M9 26h30M19 41V32c0-6 10-6 10 0v9M12 41v-7h4v7M32 41v-7h4v7M17 22c0-9 14-9 14 0M24 15v-4M10 22v-5h3v5M35 22v-5h3v5"/>,
  Pune: <path d="M5 41h38M8 41V20h9v21M31 41V20h9v21M17 24h14M8 20v-4h2v2h2v-2h2v2h2v-2h1v4M31 20v-4h1v2h2v-2h2v2h2v-2h2v4M17 24v-3h3v3M22.5 24v-3h3v3M28 24v-3h3v3M19 41V34c0-6 10-6 10 0v7M24 41V29.5"/>,
};
export const CityIcon = ({ name, size = 56 }) => lines(size, 48, 1.9, LANDMARKS[name]);

// ---------- Food in the background ----------

const FOOD = [
  <path d="M10 62L74 24c8-4 16 6 10 13L24 76c-9 5-19-7-14-14zM20 58c4 2 6 6 5 11M36 48c4 2 6 6 5 11M52 39c4 2 6 6 5 11"/>,
  <path d="M14 46h72c0 22-14 36-36 36S14 68 14 46zM22 46c4-14 14-18 28-18s24 4 28 18M34 38l3 3M48 34l3 3M62 39l3 3M40 88h20"/>,
  <path d="M12 50h76c-2 20-14 34-38 34S14 70 12 50zM20 50c0-10 8-10 8 0s8 10 8 0 8-10 8 0 8 10 8 0 8-10 8 0 8 10 8 0M58 44L88 10M66 46L95 18"/>,
  <path d="M50 14L90 80H10zM30 66h40M38 54h24M46 42h8"/>,
  <path d="M14 54c0-22 72-22 72 0zM10 54h80M14 62c8 7 14-3 22 3s14-3 22 3 16-3 28-4M16 70c4 12 64 12 68 0M36 44h2M50 40h2M64 45h2"/>,
  <path d="M18 46c-2-14 34-14 32 0s-30 14-32 0zM48 58c-2-14 34-14 32 0s-30 14-32 0zM16 66c-2-14 34-14 32 0s-30 14-32 0z"/>,
  <path d="M20 30h60l-6 56H26zM26 46h49M36 20c-4-6 4-8 0-14M50 20c-4-6 4-8 0-14M64 20c-4-6 4-8 0-14"/>,
  <path d="M72 22c16 34-14 66-54 60 34-6 40-28 38-54zM56 28c2-10 14-12 16-6M66 20c0-6 3-9 8-10"/>,
  <><circle cx="50" cy="50" r="38"/><circle cx="50" cy="50" r="30"/><path d="M50 46V24M54 48l16-15M54 52h22M52 54l16 16M50 54v22M46 53L31 69M46 50H24M47 47L32 32"/></>,
  <path d="M10 50c12-22 40-28 62-6l18-14v40L72 56c-22 22-50 16-62-6zM24 46h1M42 36c5 9 5 19 0 28M54 34c5 10 5 22 0 32"/>,
];
const STEP = 172; // from one drawing to the next

// Always the same "random" numbers from 0 to 1, so the drawing never jumps.
function randomFrom(seed) {
  return () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
}

export function FoodPattern({ width, height, seed = 3 }) {
  const random = randomFrom(seed);
  const drawings = [];
  for (let row = 0; row * STEP * 0.86 - 20 < height; row++) {
    for (let x = -40 - (row % 2) * (STEP / 2); x < width; x += STEP) {
      const place = `translate(${x + random() * 26} ${row * STEP * 0.86 - 20 + random() * 26}) rotate(${random() * 44 - 22} 50 50)`;
      drawings.push(<g key={drawings.length} transform={place}>{FOOD[(drawings.length * 7 + row * 3) % FOOD.length]}</g>);
    }
  }
  return (
    <svg className="food-pattern" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid slice" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {drawings}
    </svg>
  );
}
