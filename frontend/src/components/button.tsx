import { Button as Primitive } from '@base-ui/react/button'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export function Button({ className, ...props }: ComponentProps<typeof Primitive>) {
  return <Primitive data-slot="button" className={cn('button', className)} {...props} />
}
