export function Problem({ message }: Readonly<{ message: string | null }>) {
  return (
    message && (
      <p className="problem" role="alert">
        {message}
      </p>
    )
  );
}
