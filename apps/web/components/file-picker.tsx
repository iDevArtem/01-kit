"use client";

import { useRef } from "react";
import { Upload } from "lucide-react";
import { Button } from "@zeroone-delivery/ui";
import { fileAccept } from "@/lib/uploads";

type Props = {
  label: string;
  accept?: string;
  disabled: boolean;
  onFile: (file: File) => void;
  primary?: boolean;
};

export function FilePicker({ label, disabled, onFile, accept = fileAccept, primary = false }: Props) {
  const picker = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={picker}
        hidden
        type="file"
        accept={accept}
        disabled={disabled}
        aria-label={label}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) onFile(file);
        }}
      />
      <Button
        type="button"
        size={primary ? "md" : "sm"}
        leadingIcon={<Upload size={16} />}
        variant={primary ? "primary" : "secondary"}
        disabled={disabled}
        onClick={() => picker.current?.click()}
      >
        {label}
      </Button>
    </>
  );
}
