import { useTranslation } from 'react-i18next'
import type { AccountType } from '../types/auth'

interface AccountTypeBadgeProps {
  type: AccountType | string | null | undefined
  size?: 'sm' | 'md'
}

const LABEL_KEY: Record<AccountType, string> = {
  individual: 'accountTypeBadge.individual',
  company: 'accountTypeBadge.company',
  agency: 'accountTypeBadge.agency',
}

const VARIANT: Record<AccountType, string> = {
  individual: 'account-badge--individual',
  company: 'account-badge--company',
  agency: 'account-badge--agency',
}

function AccountTypeBadge({ type, size = 'md' }: AccountTypeBadgeProps) {
  const { t } = useTranslation()
  if (!type) return null
  const key = type as AccountType
  const label = LABEL_KEY[key] ? t(LABEL_KEY[key]) : t('accountTypeBadge.fallback')
  const variant = VARIANT[key] ?? 'account-badge--individual'
  return (
    <span
      className={`account-badge ${variant} ${size === 'sm' ? 'account-badge--sm' : ''}`}
      title={t('accountTypeBadge.title', { label })}
    >
      {label}
    </span>
  )
}

export default AccountTypeBadge
