/** The KnowledgeGap a DAPPER 0.3 ScientificAccount addresses: the first entry of its framing. */
export function accountGap(account: { framing?: string[] | null }): string | undefined {
  return account.framing?.[0] ?? undefined;
}
