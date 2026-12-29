// Mirrors backend/app/api/fcm_devices.py:DeviceResponse + DeviceRegisterRequest.

export type DevicePlatform = 'web' | 'ios' | 'android'

export interface FcmDevice {
  id: number
  token: string
  platform: DevicePlatform | string
  created_at: string
  last_used_at: string
}

export interface FcmDeviceRegister {
  token: string
  platform: DevicePlatform
}
