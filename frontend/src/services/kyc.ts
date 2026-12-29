import { api } from './api'
import type {
  KYCDocumentResponse,
  KYCDocumentType,
  KYCProfileRequest,
  KYCProfileResponse,
  KYCStatusResponse,
} from '../types/kyc'

export const kycApi = {
  getStatus: () =>
    api.get<KYCStatusResponse>('/kyc/status').then((r) => r.data),

  getProfile: () =>
    api.get<KYCProfileResponse>('/kyc/profile').then((r) => r.data),

  submitProfile: (body: KYCProfileRequest) =>
    api
      .post<KYCProfileResponse>('/kyc/profile', body)
      .then((r) => r.data),

  listDocuments: () =>
    api.get<KYCDocumentResponse[]>('/kyc/documents').then((r) => r.data),

  uploadDocument: (documentType: KYCDocumentType, file: File) => {
    const form = new FormData()
    form.append('document_type', documentType)
    form.append('file', file)
    return api
      .post<KYCDocumentResponse>('/kyc/submit', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data)
  },

  restart: () =>
    api.post<KYCStatusResponse>('/kyc/restart').then((r) => r.data),
}
