import { createApiKeyValidator } from './modules/createApiKeyValidator.js'

createApiKeyValidator({
  fieldId: 'listrr_apikey',
  validatedFieldId: 'listrr_validated',
  validatedAtFieldId: 'listrr_validated_at',
  endpoint: '/validate_listrr',
  buildPayload: (apiKey) => ({ listrr_apikey: apiKey }),
  messages: {
    failure: (data) => data.error || 'Unable to validate the Listrr API key.'
  }
})
