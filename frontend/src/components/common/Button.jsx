const VARIANT_CLASSES = {
  primary: 'ss-btn-primary',
  secondary: 'ss-btn-secondary',
  ghost: 'ss-btn-ghost',
  danger: 'ss-btn-danger',
}

const SIZE_CLASSES = {
  sm: 'px-3 py-1.5 text-xs',
  md: '',
  lg: 'px-5 py-3 text-base',
}

export default function Button({
  children,
  variant = 'primary',
  size = 'md',
  type = 'button',
  className = '',
  ...props
}) {
  const variantClass = VARIANT_CLASSES[variant] || VARIANT_CLASSES.primary
  const sizeClass = SIZE_CLASSES[size] || ''
  return (
    <button
      type={type}
      className={`${variantClass} ${sizeClass} ${className}`.trim()}
      {...props}
    >
      {children}
    </button>
  )
}
