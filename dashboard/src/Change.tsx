import { Fact } from "./Fact";

/** One thing about the claim agent as it was and as it is, or that it is the same. */
export function Change({
  name,
  before,
  after,
}: Readonly<{ name: string; before: string | null; after: string | null }>) {
  return (
    <Fact
      name={name}
      value={
        before === after ? (
          `${after ?? ""}, as before`
        ) : (
          <>
            {before} to <strong>{after}</strong>
          </>
        )
      }
    />
  );
}
