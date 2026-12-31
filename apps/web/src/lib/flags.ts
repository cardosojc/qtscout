import { connection } from 'next/server'

export type FeatureFlags = { oficio: boolean; circular: boolean; ordem: boolean }

/** On unless the server's setting says "false". */
const enabled = (value: string | undefined) => value?.trim().toLowerCase() !== 'false'

// Which document types are on: settings of the web container (compose.yaml).
export async function getFeatureFlags(): Promise<FeatureFlags> {
  // Read per request; otherwise pages would keep the values of the build.
  await connection()
  return {
    oficio: enabled(process.env.OFICIO_ENABLED),
    circular: enabled(process.env.CIRCULAR_ENABLED),
    ordem: enabled(process.env.ORDEM_SERVICO_ENABLED),
  }
}
