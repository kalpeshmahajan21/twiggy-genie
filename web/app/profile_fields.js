import { allergenChoices, CITIES, DIETS } from "./profile";

// The profile part of a form. `profile` fills in the current values.
export default function ProfileFields({ profile = {} }) {
  const saved = profile.allergens || [];
  return (
    <>
      <label>
        City
        <select name="city" defaultValue={profile.city}>{CITIES.map((city) => <option key={city}>{city}</option>)}</select>
      </label>
      <label>Delivery address <input name="address" defaultValue={profile.address} required maxLength={300} /></label>
      <label>
        Diet
        <select name="diet" defaultValue={profile.diet}>
          {Object.entries(DIETS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <fieldset>
        <legend>Allergies</legend>
        {Object.entries(allergenChoices(saved)).map(([value, label]) => (
          <label key={value} className="check">
            <input type="checkbox" name="allergens" value={value} defaultChecked={saved.includes(value)} /> {label}
          </label>
        ))}
        <p>We can only check these eight. If you have another allergy, please do not order here.</p>
      </fieldset>
      <label>
        Usual budget in Rs (optional) <input name="budget" type="number" min="1" defaultValue={profile.budget ?? ""} />
      </label>
    </>
  );
}
