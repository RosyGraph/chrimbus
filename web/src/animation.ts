import Ajv from "ajv";
import schema from "./animation.schema.json";
import type { AnimationSchema } from "./generated/animation";

const validate = new Ajv().compile<AnimationSchema>(schema);

export function validateAnimation(animationJSON: unknown) {
  if (!validate(animationJSON)) {
    const errMsg = validate.errors?.map((err) => err.message).join("\n");
    throw new Error(errMsg ?? "Invalid animation");
  }
  return animationJSON;
}
