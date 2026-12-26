import { useState } from "react";
import { ChoiceIcon, FieldIcon } from "./line_drawings";
import { allergenChoices, DIETS } from "./profile";
import { PIN } from "./steps";

// The parts of a form that "Create account" and the profile share. Every choice is a real radio button or checkbox under its tile,
// so the arrow keys, the space bar and Enter work, and a screen reader hears if it is on.

// icon: the name of a field icon, or a drawing
export function Field({ label, icon, fixed, children }) {
  return (
    <label className="field">
      {label}
      <span className={fixed ? "fixed" : ""}>{typeof icon === "string" ? <FieldIcon name={icon} /> : icon}{children}</span>
    </label>
  );
}

export function PasswordField(input) {
  const [shown, setShown] = useState(false);
  return (
    <Field label="Password" icon="lock">
      <input name="password" type={shown ? "text" : "password"} required {...input} />
      <button type="button" onClick={() => setShown(!shown)} aria-pressed={shown} aria-label="Show the password"><FieldIcon name="eye" /></button>
    </Field>
  );
}

// options: {value: label}. chosen: the values that are on at the start.
export function Tiles({ label, name, type = "radio", options, chosen = [], Icon = ChoiceIcon, className = "" }) {
  return (
    <div className={`tiles ${className}`} role={type === "radio" ? "radiogroup" : "group"} aria-label={label}>
      {Object.entries(options).map(([value, text]) => (
        <label key={value} className="tile">
          <input type={type} name={name} value={value} defaultChecked={chosen.includes(value)} required={type === "radio"} />
          <Icon name={value} />{text}
        </label>
      ))}
    </div>
  );
}

export const Diets = ({ chosen }) => <Tiles label="Diet" name="diet" options={DIETS} chosen={[chosen]} className="four diets" />;

export function Allergies({ chosen = [] }) {
  return <Tiles label="Allergies" name="allergens" type="checkbox" options={allergenChoices(chosen)} chosen={chosen} className="four small" />;
}

// children: the city, next to the PIN code
export function AddressFields({ saved, pinRequired, autoFocus, children }) {
  return (
    <>
      <Field label="Flat, house, building" icon="house"><input name="address" required autoFocus={autoFocus} maxLength={300} autoComplete="address-line1" placeholder="Flat 12, Modern Colony" defaultValue={saved.address} /></Field>
      <Field label="Street, area, landmark" icon="map"><input name="address_line2" maxLength={140} autoComplete="address-line2" placeholder="Shivajinagar, near the station" defaultValue={saved.address_line2 ?? ""} /></Field>
      <div className="two pin-row">
        <Field label="PIN code" icon="num"><input name="pincode" required={pinRequired} inputMode="numeric" pattern={PIN} title="6 digits, the first is not 0" maxLength={6} autoComplete="postal-code" placeholder="411005" defaultValue={saved.pincode ?? ""} /></Field>
        {children}
      </div>
    </>
  );
}

// A checkbox that looks like a switch. The space bar works, and a screen reader says "on" or "off".
export function Switch({ children, on, onChange }) {
  return <label className="switch">{children}<input type="checkbox" role="switch" checked={on} onChange={(event) => onChange(event.target.checked)} /></label>;
}

export const ONLY_EIGHT = "We can only check these eight. If you have another allergy, please do not order here.";
