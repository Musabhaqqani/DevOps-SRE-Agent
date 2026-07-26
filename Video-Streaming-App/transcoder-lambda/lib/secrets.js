import { GetSecretValueCommand, SecretsManagerClient } from "@aws-sdk/client-secrets-manager";

const client = new SecretsManagerClient({});

// Cached at module scope so a warm Lambda invocation reuses the values
// fetched on cold start instead of calling Secrets Manager on every request.
let cached = null;

async function getSecretValue(arn) {
  const response = await client.send(new GetSecretValueCommand({ SecretId: arn }));
  return response.SecretString;
}

export async function loadSecrets(env = process.env) {
  if (cached) return cached;

  const [databaseUrl, b2ApplicationKeyId, b2ApplicationKey, transcodeTriggerSecret] = await Promise.all([
    getSecretValue(env.DATABASE_URL_SECRET_ARN),
    getSecretValue(env.B2_APPLICATION_KEY_ID_SECRET_ARN),
    getSecretValue(env.B2_APPLICATION_KEY_SECRET_ARN),
    getSecretValue(env.TRANSCODE_TRIGGER_SECRET_ARN),
  ]);

  cached = { databaseUrl, b2ApplicationKeyId, b2ApplicationKey, transcodeTriggerSecret };
  return cached;
}
