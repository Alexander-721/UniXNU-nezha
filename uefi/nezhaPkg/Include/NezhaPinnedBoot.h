// SPDX-License-Identifier: BSD-2-Clause-Patent
#ifndef NEZHA_PINNED_BOOT_H_
#define NEZHA_PINNED_BOOT_H_

#include <Uefi.h>

#define NEZHA_PINNED_BOOT_REVISION  1U

typedef struct _NEZHA_PINNED_BOOT_PROTOCOL NEZHA_PINNED_BOOT_PROTOCOL;

typedef
EFI_STATUS
(EFIAPI *NEZHA_PINNED_BOOT_SELECT)(
  IN  NEZHA_PINNED_BOOT_PROTOCOL  *This,
  IN  UINT32                      Environment,
  OUT EFI_HANDLE                  *Volume
  );

struct _NEZHA_PINNED_BOOT_PROTOCOL {
  UINT32                    Revision;
  NEZHA_PINNED_BOOT_SELECT  SelectPayload;
};

extern EFI_GUID  gNezhaPinnedBootProtocolGuid;

#endif
