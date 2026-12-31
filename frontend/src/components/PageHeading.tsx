interface Props {
  children: string;
  className?: string;
}

/** The page's h1, which also names the browser tab. (React moves <title> into <head>.) */
export function PageHeading({ children, className = '' }: Props) {
  return (
    <>
      <title>{`${children} · Junkyard Radar`}</title>
      <h1 className={`text-2xl font-semibold ${className}`}>{children}</h1>
    </>
  );
}
