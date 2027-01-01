"""A conditional upper band for mean receipt rates. Hardware timing is outside this model."""
from join121 import UNIT,DAY,need
# For X Poisson(mu) and 0<=k<mu, Chernoff gives P(X<=k)<=exp(-(mu-k)^2/(2mu)).
# Replace exp(-x) with (1+x/256)^(-256) rounded up in the direction of a weaker bound.
def fraction(k,speed,t=DAY):
    m=speed*10**12*t
    x=k*UNIT
    if x>=m:return 1,1
    a=512*m*UNIT
    b=a+(m-x)**2
    return a**256,b**256
def sufficient(k,speed,count):
    n,d=fraction(k,speed)
    return 100*count*n<=d
def upper(k,count):
    need(type(k) is int and type(count) is int and 0<=k<10000 and 0<count<10**8,'band input')
    lo=0;hi=2000
    need(sufficient(k,hi,count),'bracket')
    while hi-lo>1:
        m=(hi+lo)//2
        if sufficient(k,m,count):hi=m
        else:lo=m
    need(not sufficient(k,lo,count) and sufficient(k,hi,count),'band threshold')
    return hi
def band(k,count):
    n,d=fraction(k,400)
    n*=count
    digits=0
    if n<=d:
        while n*10<=d:n*=10;digits+=1
    return dict(observed_peak=k,windows=count,coverage_percent=99,
        per_day_ceil_TH=upper(k,count),decimal_bound_at_400=digits)
