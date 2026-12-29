export type KYCStatus = 'pending' | 'submitted' | 'approved' | 'rejected'

export type KYCDecision = 'approved' | 'rejected' | 'needs_review'

export type KYCDocumentType =
  | 'identity_card'
  | 'passport'
  | 'selfie'
  | 'proof_of_address'

export interface KYCStatusResponse {
  kyc_status: KYCStatus
  submitted_at: string | null
  reviewed_at: string | null
  rejection_reason: string | null
}

export interface KYCDocumentResponse {
  id: number
  document_type: KYCDocumentType
  original_filename: string
  submitted_at: string
}

export interface KYCProfileRequest {
  cnp: string
  birth_date: string // YYYY-MM-DD
  county: string
}

export interface KYCProfileResponse {
  cnp_masked: string
  birth_date: string
  county: string
  submitted_at: string
  updated_at: string
}

export const ROMANIAN_COUNTIES: readonly { code: string; name: string }[] = [
  { code: 'AB', name: 'Alba' },
  { code: 'AR', name: 'Arad' },
  { code: 'AG', name: 'Argeș' },
  { code: 'BC', name: 'Bacău' },
  { code: 'BH', name: 'Bihor' },
  { code: 'BN', name: 'Bistrița-Năsăud' },
  { code: 'BT', name: 'Botoșani' },
  { code: 'BV', name: 'Brașov' },
  { code: 'BR', name: 'Brăila' },
  { code: 'BZ', name: 'Buzău' },
  { code: 'CS', name: 'Caraș-Severin' },
  { code: 'CL', name: 'Călărași' },
  { code: 'CJ', name: 'Cluj' },
  { code: 'CT', name: 'Constanța' },
  { code: 'CV', name: 'Covasna' },
  { code: 'DB', name: 'Dâmbovița' },
  { code: 'DJ', name: 'Dolj' },
  { code: 'GL', name: 'Galați' },
  { code: 'GR', name: 'Giurgiu' },
  { code: 'GJ', name: 'Gorj' },
  { code: 'HR', name: 'Harghita' },
  { code: 'HD', name: 'Hunedoara' },
  { code: 'IL', name: 'Ialomița' },
  { code: 'IS', name: 'Iași' },
  { code: 'IF', name: 'Ilfov' },
  { code: 'MM', name: 'Maramureș' },
  { code: 'MH', name: 'Mehedinți' },
  { code: 'MS', name: 'Mureș' },
  { code: 'NT', name: 'Neamț' },
  { code: 'OT', name: 'Olt' },
  { code: 'PH', name: 'Prahova' },
  { code: 'SM', name: 'Satu Mare' },
  { code: 'SJ', name: 'Sălaj' },
  { code: 'SB', name: 'Sibiu' },
  { code: 'SV', name: 'Suceava' },
  { code: 'TR', name: 'Teleorman' },
  { code: 'TM', name: 'Timiș' },
  { code: 'TL', name: 'Tulcea' },
  { code: 'VS', name: 'Vaslui' },
  { code: 'VL', name: 'Vâlcea' },
  { code: 'VN', name: 'Vrancea' },
  { code: 'B', name: 'București' },
]
