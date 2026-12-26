import { useState } from "react";
import { ChoiceIcon, FieldIcon } from "./line_drawings";
import { allergenChoices, DIETS } from "./profile";

// The parts of a form that "Create account" and the profile share. Every choice is a real radio button or checkbox under its tile,
// so the arrow keys, the space bar and Enter work, and a screen reader hears if it is on.

export function Field({ label, icon, fixed, children }) {
  return (
    <label className="field">
      {label}
      <span className={fixed ? "fixed" : ""}><FieldIcon name={icon} />{children}</span>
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

export const Diets = ({ chosen }) => <Tiles label="Diet" name="diet" options={DIETS} chosen={[chosen]} className="four" />;

export function Allergies({ chosen = [] }) {
  return <Tiles label="Allergies" name="allergens" type="checkbox" options={allergenChoices(chosen)} chosen={chosen} className="four small" />;
}

export const ONLY_EIGHT = "We can only check these eight. If you have another allergy, please do not order here.";
