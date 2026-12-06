const WIDTH = {
  /** Обычные страницы: общая центрированная колонка, узкий контент прижат влево внутри неё */
  default: 'max-w-4xl',
  /** Лента и похожие двухколоночные экраны */
  wide: 'max-w-6xl',
  /** Статистика */
  stats: 'max-w-5xl',
  /** Календарь на 12 месяцев */
  calendar: 'max-w-6xl',
}

/**
 * Центрирует колонку контента. Узкие формы кладите внутрь с `max-w-lg` без mx-auto —
 * тогда левый край совпадает с обычными страницами.
 */
export default function PageContainer({ variant = 'default', className = '', as: Tag = 'div', children, ...rest }) {
  const widthClass = WIDTH[variant] || WIDTH.default
  return (
    <Tag className={`mx-auto w-full px-4 ${widthClass} ${className}`.trim()} {...rest}>
      {children}
    </Tag>
  )
}
