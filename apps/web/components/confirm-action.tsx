"use client";

import type { Copy } from "@/lib/i18n";
import { useState, type ReactNode } from "react";
import { Button, Dialog, IconButton, Input, Text, type ButtonProps } from "@zeroone-delivery/ui";
import { useAccount } from "./session";

type Props = Pick<ButtonProps, "disabled" | "variant" | "size" | "aria-label" | "className"> & {
  label: string;
  icon?: ReactNode;
  message: string;
  revision: number;
  confirmName?: string;
  destructive?: boolean;
  onConfirm: (name: string) => void;
};

// A background refresh must not carry consent over to a changed resource.
export function ConfirmAction({ revision, ...props }: Props) {
  return <Action key={revision} {...props} />;
}

function Action({
  label,
  icon,
  message,
  confirmName,
  destructive = true,
  onConfirm,
  ...trigger
}: Omit<Props, "revision">) {
  const { t } = useAccount();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  function dismiss() {
    setOpen(false);
    setName("");
  }
  const mismatch = confirmName !== undefined && name.trim() !== confirmName;
  return (
    <>
      {icon ? (
        <IconButton
          variant="ghost"
          size="sm"
          label={trigger["aria-label"] ?? label}
          title={label}
          disabled={trigger.disabled}
          aria-haspopup="dialog"
          onClick={() => setOpen(true)}
        >
          {icon}
        </IconButton>
      ) : (
        <Button variant="ghost" size="sm" {...trigger} aria-haspopup="dialog" onClick={() => setOpen(true)}>
          {label}
        </Button>
      )}
      <Dialog
        open={open}
        title={label}
        closeLabel={t.close}
        onDismiss={dismiss}
        actions={
          <>
            <Button variant="secondary" onClick={dismiss}>
              {t.cancel}
            </Button>
            <Button
              variant={destructive ? "danger" : "primary"}
              disabled={mismatch || trigger.disabled}
              onClick={() => {
                if (mismatch) return;
                dismiss();
                onConfirm(name.trim());
              }}
            >
              {label}
            </Button>
          </>
        }
      >
        <Text className="confirm-message">{message}</Text>
        {confirmName !== undefined && (
          <Input
            label={t.teamName}
            autoComplete="off"
            value={name}
            onChange={(e) => setName(e.target.value)}
            error={mismatch && name ? t.nameMismatch : undefined}
          />
        )}
      </Dialog>
    </>
  );
}

export function DiscardDialog({
  t,
  open,
  onKeep,
  onDiscard,
}: {
  t: Copy;
  open: boolean;
  onKeep: () => void;
  onDiscard: () => void;
}) {
  return (
    <Dialog
      open={open}
      title={t.discard}
      closeLabel={t.close}
      onDismiss={onKeep}
      actions={
        <>
          <Button variant="secondary" onClick={onKeep}>
            {t.keepEditing}
          </Button>
          <Button variant="danger" onClick={onDiscard}>
            {t.discardAction}
          </Button>
        </>
      }
    >
      <Text>{t.discardHint}</Text>
    </Dialog>
  );
}
