export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  const { className = "", ...rest } = props;
  return (
    <input
      {...rest}
      className={`w-full rounded-[12px] bg-fill-2 px-4 py-3 text-[17px] outline-none placeholder:text-label-3 focus:ring-2 focus:ring-tint/40 ${className}`}
    />
  );
}

export function TextArea(
  props: React.TextareaHTMLAttributes<HTMLTextAreaElement>
) {
  const { className = "", ...rest } = props;
  return (
    <textarea
      {...rest}
      className={`w-full resize-none rounded-[12px] bg-fill-2 px-4 py-3 text-[17px] outline-none placeholder:text-label-3 focus:ring-2 focus:ring-tint/40 ${className}`}
    />
  );
}
