import policy from '../../config/password-policy.json'
export const passwordPolicy = policy
export const passwordMessage = `La contraseña debe tener entre ${policy.minLength} y ${policy.maxLength} caracteres`
export const passwordRule = value => {
  const length = [...(value || '')].length
  return (length >= policy.minLength && length <= policy.maxLength) || passwordMessage
}
export const passwordCounter = value => [...(value || '')].length
